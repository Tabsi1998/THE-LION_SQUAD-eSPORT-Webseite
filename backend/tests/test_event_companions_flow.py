"""Begleitpersonen mit Namen, Zugang und Stimme (#2615).

- Bei der Anmeldung stehen Begleitpersonen mit Namen (Pflicht) und freiwillig mit Mail. Die Zahl ``companion_count``
  bleibt und ist immer die Länge der Liste - Plätze, Preis und Warteliste rechnen weiter mit ihr. Ohne Liste gilt die
  Zahl allein wie bisher (Altbestand, Discord, App).
- Zugang: ein persönlicher Link (ein Zugangslink mit Zweck ``companion``) oder das Konto, das die Begleitung selbst
  verknüpft. Nur dieses Event; er endet mit dem Abmelden der anmeldenden Person, dem Entfernen der Begleitung oder einem
  neuen Link.
- Abstimmen: je Abstimmung einstellbar (``voters``); eine Stimme je Begleitperson, nur mit eigenem, verknüpftem Konto
  (Entscheidung 29.11.2026). Ein Konto stimmt je Event genau einmal.
- Review-Proben P1-P10 (Spam über die Einladung, Konto in zwei Anmeldungen, übernommene Begleitung, Abmelden, Umstellen
  nach Stimmen, Sperre beim Entfernen, Auskunft, Ablauf und Token, Mail-Reste, Begleitung an der Tür) stehen als eigene
  Tests weiter unten.
- Datenschutz: Namen und Mail sieht nur die Verwaltung und die anmeldende Person - nie die öffentliche Seite, nie das
  Protokoll. Löschung mit dem Event, mit dem Konto der anmeldenden Person und nach der Frist; die Auskunft nimmt sie mit.

Namen sind erfunden; es wird nichts echt verschickt (Mails landen nur in der Warteschlange der Testdatenbank). Die Uhr
steht fest, wo es auf sie ankommt.
"""
import asyncio
import json
import pathlib
import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402

NOW = datetime(2026, 12, 1, 18, 0, tzinfo=timezone.utc)
PARTY = (NOW + timedelta(days=30)).isoformat()


@pytest_asyncio.fixture
async def flow(monkeypatch):
    from services import access_links, event_companions, event_polls, event_registration

    for module in (access_links, event_companions, event_polls, event_registration):
        monkeypatch.setattr(module, "now_utc", lambda: NOW)
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def person(flow, name, *, role="player", member=False):
    """``member``: Vereinsmitglied - das Event ist nur für Mitglieder sichtbar, Begleitungen sind keine."""
    user = await flow.add_user(role=role, name=name)
    fields = {"email": f"{name}@lionsquad-test.at", "is_club_member": member}
    await flow.db.users.update_one({"id": user["id"]}, {"$set": fields})
    user.update(fields)
    return user


async def make_event(flow, leitung, **extra):
    flow.act_as(leitung)
    payload = {"name": "Silvesterparty", "status": "registration_open", "visibility": "members", "has_registration": True,
               "allow_companions": True, "max_companions_per_registration": 2, "show_participants": True,
               "location": "Vereinsheim", "start_date": PARTY, **extra}
    response = await flow.post("/api/events", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


async def setup(flow, **extra):
    leitung = await person(flow, "leitung", role="tournament_admin")
    event = await make_event(flow, leitung, **extra)
    people = {name: await person(flow, name, member=name != "fremd") for name in ("paula", "max", "fremd")}
    return leitung, event, people


async def register(flow, event, user, companions=None, **body):
    flow.act_as(user)
    payload = {**body}
    if companions is not None:
        payload["companions"] = companions
    return await flow.post(f"/api/events/{event['id']}/registrations", json=payload)


async def own(flow, event, user):
    flow.act_as(user)
    response = await flow.get(f"/api/events/{event['slug']}")
    assert response.status_code == 200, response.text
    return response.json()["own_registration"]


async def link_for(flow, event, user, companion_id, **body):
    flow.act_as(user)
    response = await flow.post(f"/api/events/{event['id']}/registrations/me/companions/{companion_id}/link", json=body)
    assert response.status_code == 200, response.text
    data = response.json()
    return parse_qs(urlparse(data["url"]).query)["access"][0], data


async def as_link(flow, event, token, user=None):
    flow.act_as(user)
    return await flow.get(f"/api/events/{event['slug']}", params={"access": token})


async def paula_with_guests(flow, event, paula):
    response = await register(flow, event, paula, [{"name": "Gast Anna", "email": "anna@gast-test.at"}, {"name": "Gast Ben"}])
    assert response.status_code == 200, response.text
    return response.json()


async def create_poll(flow, leitung, event, **extra):
    flow.act_as(leitung)
    body = {"question": "Welche Rodelbahn?", "options": [{"label": "Rodelbahn A"}, {"label": "Rodelbahn B"}],
            "max_choices": 1, "results_visibility": "live", **extra}
    response = await flow.post(f"/api/admin/events/{event['id']}/polls", json=body)
    assert response.status_code == 200, response.text
    return response.json()


async def vote(flow, event, poll, choices, *, user=None, token=None):
    flow.act_as(user)
    return await flow.put(f"/api/events/{event['id']}/polls/{poll['id']}/vote", json={"choices": choices},
                          params={"access": token} if token else None)


def names_in(value) -> str:
    return json.dumps(value, ensure_ascii=False)


# --------------------------------------------------------------------------- Anmeldung
@pytest.mark.asyncio
async def test_register_with_named_companions_keeps_the_count_in_sync(flow):
    _leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    assert data["companion_count"] == 2 and data["seat_count"] == 3
    assert [item["name"] for item in data["companions"]] == ["Gast Anna", "Gast Ben"]
    assert data["companions"][0]["email"] == "anna@gast-test.at" and "user_id" not in data["companions"][0]
    stored = await flow.db.event_registrations.find_one({"id": data["id"]}, {"_id": 0})
    assert stored["companion_count"] == len(stored["companions"]) == 2
    flow.act_as(people["max"])
    summary = (await flow.get(f"/api/events/{event['slug']}")).json()["registration_summary"]
    assert summary["companion_count"] == 2 and summary["reserved_seats"] == 3


@pytest.mark.asyncio
@pytest.mark.parametrize("body, status, word", [
    ({"companions": [{"name": " "}]}, 400, "Namen"),
    ({"companions": [{"name": "A"}, {"name": "B"}, {"name": "C"}]}, 400, "Maximal 2"),
    ({"companions": [{"name": "A", "email": "keine-mail"}]}, 400, "E-Mail"),
    ({"companions": [{"name": "A"}], "companion_count": 2}, 400, "passt nicht"),
    ({"companions": [{"name": "A", "id": "fremde-kennung"}]}, 400, "gibt es"),
])
async def test_wrong_companion_input_is_refused(flow, body, status, word):
    _leitung, event, people = await setup(flow)
    response = await register(flow, event, people["paula"], **body)
    assert response.status_code == status and word in response.json()["detail"]
    assert not await flow.db.event_registrations.count_documents({"event_id": event["id"]})


@pytest.mark.asyncio
async def test_no_companions_allowed_means_no_names_either(flow):
    _leitung, event, people = await setup(flow, allow_companions=False, max_companions_per_registration=0)
    response = await register(flow, event, people["paula"], [{"name": "Gast Anna"}])
    assert response.status_code == 400 and "keine Begleitpersonen" in response.json()["detail"]


@pytest.mark.asyncio
async def test_without_names_everything_stays_as_before(flow):
    _leitung, event, people = await setup(flow)
    response = await register(flow, event, people["paula"], companion_count=2)
    assert response.status_code == 200 and response.json()["companion_count"] == 2
    assert "companions" not in response.json()
    stored = await flow.db.event_registrations.find_one({"event_id": event["id"]}, {"_id": 0})
    assert "companions" not in stored
    flow.act_as(people["paula"])
    changed = await flow.patch(f"/api/events/{event['id']}/registrations/me", json={"companion_count": 1})
    assert changed.status_code == 200 and changed.json()["companion_count"] == 1
    # Altbestand bekommt Namen: die Zahl bleibt, die Liste kommt dazu.
    named = await flow.patch(f"/api/events/{event['id']}/registrations/me", json={"companions": [{"name": "Gast Anna"}]})
    assert named.status_code == 200 and named.json()["companion_count"] == 1 and named.json()["companions"][0]["name"] == "Gast Anna"


@pytest.mark.asyncio
async def test_self_edit_adds_renames_and_removes_with_the_count(flow):
    _leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    anna, ben = data["companions"]
    flow.act_as(people["paula"])
    renamed = await flow.patch(f"/api/events/{event['id']}/registrations/me",
                               json={"companions": [{"id": anna["id"], "name": "Gast Anna B."}, {"id": ben["id"], "name": "Gast Ben"}]})
    assert renamed.status_code == 200 and renamed.json()["companions"][0]["name"] == "Gast Anna B."
    assert renamed.json()["companion_count"] == 2
    removed = await flow.patch(f"/api/events/{event['id']}/registrations/me", json={"companions": [{"id": ben["id"], "name": "Gast Ben"}]})
    assert removed.status_code == 200 and removed.json()["companion_count"] == 1 and removed.json()["seat_count"] == 2
    # Mit Namen ändert die Zahl allein nichts mehr - wer fiele weg?
    only_count = await flow.patch(f"/api/events/{event['id']}/registrations/me", json={"companion_count": 2})
    assert only_count.status_code == 409 and "Namen" in only_count.json()["detail"]
    too_many = await flow.patch(f"/api/events/{event['id']}/registrations/me",
                                json={"companions": [{"name": "A"}, {"name": "B"}, {"name": "C"}]})
    assert too_many.status_code == 400
    stored = await flow.db.event_registrations.find_one({"event_id": event["id"], "user_id": people["paula"]["id"]}, {"_id": 0})
    assert stored["companion_count"] == len(stored["companions"]) == 1


@pytest.mark.asyncio
async def test_parallel_edits_never_break_the_count(flow):
    _leitung, event, people = await setup(flow, max_participants=4)
    data = await paula_with_guests(flow, event, people["paula"])
    flow.act_as(people["paula"])
    base = [{"id": item["id"], "name": item["name"]} for item in data["companions"]]
    first = flow.patch(f"/api/events/{event['id']}/registrations/me", json={"companions": base[:1]})
    second = flow.patch(f"/api/events/{event['id']}/registrations/me", json={"companions": base[1:]})
    results = await asyncio.gather(first, second)
    # Beide schicken die ganze Liste: die zweite kennt Ben nach der ersten nicht mehr (400) oder kommt zuerst durch.
    assert sorted(response.status_code for response in results) in ([200, 200], [200, 400], [200, 409])
    stored = await flow.db.event_registrations.find_one({"event_id": event["id"], "user_id": people["paula"]["id"]}, {"_id": 0})
    assert stored["companion_count"] == len(stored["companions"]) == 1
    assert stored["seat_count"] == 2


@pytest.mark.asyncio
async def test_more_companions_need_free_seats(flow):
    _leitung, event, people = await setup(flow, max_participants=3)
    assert (await register(flow, event, people["max"], [{"name": "Gast Carla"}])).status_code == 200
    data = (await register(flow, event, people["paula"])).json()
    assert data["status"] == "registered"
    flow.act_as(people["paula"])
    response = await flow.patch(f"/api/events/{event['id']}/registrations/me", json={"companions": [{"name": "Gast Anna"}, {"name": "Gast Ben"}]})
    assert response.status_code == 409 and "Platz" in response.json()["detail"]


# --------------------------------------------------------------------------- Zugang
@pytest.mark.asyncio
async def test_the_personal_link_opens_only_this_event(flow):
    leitung, event, people = await setup(flow)
    other = await make_event(flow, leitung, name="Weihnachtsfeier")
    data = await paula_with_guests(flow, event, people["paula"])
    token, _ = await link_for(flow, event, people["paula"], data["companions"][0]["id"])
    # Ohne Konto, Event nur für Mitglieder: mit dem Link sichtbar, ohne nicht.
    assert (await as_link(flow, event, "")).status_code == 403
    page = await as_link(flow, event, token)
    assert page.status_code == 200
    body = page.json()
    assert body["companion_access"]["name"] == "Gast Anna" and body["companion_access"]["registrant_name"]
    assert body["own_registration"] is None
    # Nur der eigene Eintrag: weder die andere Begleitung noch Mail-Adressen stehen auf der Seite.
    text = names_in(body)
    assert "Gast Ben" not in text and "anna@gast-test.at" not in text
    # Dieser Link öffnet kein anderes Event, und ein erfundener Link nichts.
    assert (await as_link(flow, other, token)).status_code == 403
    assert (await as_link(flow, event, "erfunden-" + token[:10])).status_code == 403
    # Die Abstimmungen und Hinweise derselben Seite gehen mit dem Link, eine eigene Anmeldung nicht.
    flow.act_as(None)
    assert (await flow.get(f"/api/events/{event['id']}/polls", params={"access": token})).status_code == 200


@pytest.mark.asyncio
async def test_a_companion_link_is_no_ticket_to_register(flow):
    _leitung, event, people = await setup(flow, visibility="internal")
    flow.act_as(people["paula"])
    await flow.db.event_registrations.insert_one({
        "id": "reg-paula", "event_id": event["id"], "user_id": people["paula"]["id"], "display_name": "paula", "status": "registered",
        "companion_count": 1, "seat_count": 2, "companions": [{"id": "c-anna", "name": "Gast Anna", "email": None, "user_id": None,
                                                               "link_id": None, "invited_at": None, "created_at": NOW.isoformat()}],
        "created_at": NOW.isoformat(), "updated_at": NOW.isoformat()})
    token, _ = await link_for(flow, event, people["paula"], "c-anna")
    assert (await as_link(flow, event, token, people["fremd"])).status_code == 200
    flow.act_as(people["fremd"])
    response = await flow.post(f"/api/events/{event['id']}/registrations", json={}, params={"access": token})
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_access_ends_with_cancel_removal_and_a_new_link(flow):
    leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    anna, ben = data["companions"]
    old, _ = await link_for(flow, event, people["paula"], anna["id"])
    new, _ = await link_for(flow, event, people["paula"], anna["id"])
    assert (await as_link(flow, event, old)).status_code == 403
    assert (await as_link(flow, event, new)).status_code == 200
    ben_token, _ = await link_for(flow, event, people["paula"], ben["id"])
    # Die Verwaltung entfernt Ben: sein Link endet, die Zahl sinkt.
    flow.act_as(leitung)
    removed = await flow.delete(f"/api/events/{event['id']}/registrations/{data['id']}/companions/{ben['id']}")
    assert removed.status_code == 200 and removed.json()["companion_count"] == 1
    assert [item["name"] for item in removed.json()["companions"]] == ["Gast Anna"]
    assert (await as_link(flow, event, ben_token)).status_code == 403
    flow.act_as(leitung)
    again = await flow.delete(f"/api/events/{event['id']}/registrations/{data['id']}/companions/{ben['id']}")
    assert again.status_code == 404
    # Paula meldet sich ab: auch Annas Link endet.
    flow.act_as(people["paula"])
    done = await flow.delete(f"/api/events/{event['id']}/registrations/me")
    assert done.status_code == 200
    assert (await as_link(flow, event, new)).status_code == 403
    # Neu angemeldet: die alte Liste gilt nicht mehr, der alte Link auch nicht.
    assert (await register(flow, event, people["paula"], companion_count=1)).status_code == 200
    stored = await flow.db.event_registrations.find_one({"id": data["id"]}, {"_id": 0})
    assert "companions" not in stored and stored["companion_count"] == 1
    assert (await as_link(flow, event, new)).status_code == 403


@pytest.mark.asyncio
async def test_only_the_registrant_makes_links_for_her_companions(flow):
    _leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    assert (await register(flow, event, people["max"], [{"name": "Gast Carla"}])).status_code == 200
    flow.act_as(people["max"])
    response = await flow.post(f"/api/events/{event['id']}/registrations/me/companions/{data['companions'][0]['id']}/link", json={})
    assert response.status_code == 404
    flow.act_as(people["fremd"])
    response = await flow.post(f"/api/events/{event['id']}/registrations/me/companions/{data['companions'][0]['id']}/link", json={})
    assert response.status_code == 404
    flow.act_as(None)
    response = await flow.post(f"/api/events/{event['id']}/registrations/me/companions/{data['companions'][0]['id']}/link", json={})
    assert response.status_code == 401
    flow.act_as(people["max"])
    response = await flow.delete(f"/api/events/{event['id']}/registrations/{data['id']}/companions/{data['companions'][0]['id']}")
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_companion_links_are_not_listed_as_special_links(flow):
    leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    await link_for(flow, event, people["paula"], data["companions"][0]["id"])
    flow.act_as(leitung)
    rows = (await flow.get("/api/access-links", params={"target_type": "event", "target_id": event["id"]})).json()
    assert rows == []
    done = await flow.post("/api/access-links/cleanup", params={"target_type": "event", "target_id": event["id"]})
    assert done.json()["deactivated"] == 0


@pytest.mark.asyncio
async def test_a_companion_links_her_account_and_then_needs_no_link(flow):
    _leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    token, _ = await link_for(flow, event, people["paula"], data["companions"][0]["id"])
    anna = await person(flow, "anna")
    flow.act_as(anna)
    assert (await flow.get(f"/api/events/{event['slug']}")).status_code == 403
    claimed = await flow.post(f"/api/events/{event['id']}/companion/account", params={"access": token})
    assert claimed.status_code == 200 and claimed.json()["is_you"] is True
    page = await flow.get(f"/api/events/{event['slug']}")
    assert page.status_code == 200 and page.json()["companion_access"]["account_linked"] is True
    # Der Link gilt jetzt nur noch mit Annas Konto.
    assert (await as_link(flow, event, token)).status_code == 403
    assert (await as_link(flow, event, token, people["fremd"])).status_code == 403
    flow.act_as(people["fremd"])
    taken = await flow.post(f"/api/events/{event['id']}/companion/account", params={"access": token})
    assert taken.status_code == 404
    # Paula sieht nur „Konto verknüpft“, nicht welches.
    mine = (await own(flow, event, people["paula"]))["companions"][0]
    assert mine["account_linked"] is True and "user_id" not in mine
    # Als Begleitung dabei - eine eigene Anmeldung belegte einen zweiten Platz (auch wenn sie das Event sonst sähe).
    await flow.db.events.update_one({"id": event["id"]}, {"$set": {"visibility": "community"}})
    response = await register(flow, event, anna)
    assert response.status_code == 409 and "Begleitung" in response.json()["detail"]


@pytest.mark.asyncio
async def test_the_registrant_and_other_registrants_cannot_claim(flow):
    _leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    assert (await register(flow, event, people["max"])).status_code == 200
    token, _ = await link_for(flow, event, people["paula"], data["companions"][0]["id"])
    for who in (people["paula"], people["max"]):
        flow.act_as(who)
        response = await flow.post(f"/api/events/{event['id']}/companion/account", params={"access": token})
        assert response.status_code == 409, response.text


# --------------------------------------------------------------------------- Mail
@pytest.mark.asyncio
async def test_a_mail_goes_only_when_the_registrant_asks(flow):
    _leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    anna, ben = data["companions"]
    await link_for(flow, event, people["paula"], anna["id"])
    invites = {"template_key": "event_companion_invite"}
    assert await flow.db.mail_jobs.count_documents(invites) == 0
    _token, sent = await link_for(flow, event, people["paula"], anna["id"], send_mail=True)
    assert sent["mail"]["ok"] is True
    jobs = await flow.db.mail_jobs.find(invites, {"_id": 0}).to_list(10)
    assert [job["to"] for job in jobs] == ["anna@gast-test.at"] and jobs[0]["template_key"] == "event_companion_invite"
    flow.act_as(people["paula"])
    again = await flow.post(f"/api/events/{event['id']}/registrations/me/companions/{anna['id']}/link", json={"send_mail": True})
    assert again.status_code == 429
    no_mail = await flow.post(f"/api/events/{event['id']}/registrations/me/companions/{ben['id']}/link", json={"send_mail": True})
    assert no_mail.status_code == 400
    # Im Protokoll weder Name noch Adresse.
    logs = names_in(await flow.db.audit_logs.find({}, {"_id": 0}).to_list(200))
    assert "anna@gast-test.at" not in logs and "Gast Anna" not in logs and "Gast Ben" not in logs


# --------------------------------------------------------------------------- Abstimmen
# Entscheidung 29.11.2026: Begleit-Stimmen zählen nur mit eigenem, verknüpftem Konto. Über den Link allein sieht die
# Begleitung das Event, stimmt aber nicht ab (Review 5: keine erfundenen Namen mit Stimmen, keine zweite Stimme eines
# Mitglieds über einen fremden Link). Ein Konto stimmt je Event genau einmal.

async def claim_as(flow, event, token, name):
    account = await person(flow, name)
    flow.act_as(account)
    done = await flow.post(f"/api/events/{event['id']}/companion/account", params={"access": token})
    assert done.status_code == 200, done.text
    return account


async def admin_poll(flow, leitung, event, poll):
    flow.act_as(leitung)
    return next(item for item in (await flow.get(f"/api/admin/events/{event['id']}/polls")).json() if item["id"] == poll["id"])


@pytest.mark.asyncio
async def test_companions_vote_only_with_their_own_account(flow):
    leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    token, _ = await link_for(flow, event, people["paula"], data["companions"][0]["id"])
    members_only = await create_poll(flow, leitung, event)
    with_guests = await create_poll(flow, leitung, event, voters="with_companions", question="Garage oder Garten?")
    assert members_only["eligible_count"] == 1 and with_guests["eligible_count"] == 1
    code = with_guests["options"][1]["code"]
    # Nur mit dem Link: sehen ja, abstimmen nein - mit freundlichem Satz.
    refused = await vote(flow, event, with_guests, [code], token=token)
    assert refused.status_code == 403 and "verknüpfe deinen Link mit deinem Konto" in refused.json()["detail"]
    shown = next(item for item in (await as_link(flow, event, token)).json()["polls"] if item["id"] == with_guests["id"])
    assert shown["can_vote"] is False and shown["reason"] == "companion_needs_account"
    anna = await claim_as(flow, event, token, "anna")
    assert (await admin_poll(flow, leitung, event, with_guests))["eligible_count"] == 2
    refused = await vote(flow, event, members_only, [members_only["options"][0]["code"]], user=anna)
    assert refused.status_code == 403 and "Angemeldeten selbst" in refused.json()["detail"]
    accepted = await vote(flow, event, with_guests, [code], user=anna)
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["rights"][0]["for"] == "companion" and accepted.json()["rights"][0]["state"] == "used"
    changed = await vote(flow, event, with_guests, [with_guests["options"][0]["code"]], user=anna)
    assert changed.status_code == 200
    rows = await flow.db.event_poll_votes.find({"poll_id": with_guests["id"]}, {"_id": 0}).to_list(10)
    assert len(rows) == 1 and rows[0]["voter_key"] == f"companion:{data['companions'][0]['id']}" and rows[0]["user_id"] == anna["id"]
    guests = await admin_poll(flow, leitung, event, with_guests)
    assert guests["voters_count"] == 1 and guests["result"]["valid"] == 1
    # Ohne Link und ohne Konto: 401 wie bisher; ein fremder Link: 403.
    assert (await vote(flow, event, with_guests, [code])).status_code == 401
    assert (await vote(flow, event, with_guests, [code], token="erfunden")).status_code == 403


@pytest.mark.asyncio
async def test_review_p3_p4_links_alone_give_no_extra_votes(flow):
    """P3: Paula stimmt über die Links ihrer Begleitungen nicht mit ab. P4: Ein Mitglied stimmt über einen fremden
    Begleit-Link kein zweites Mal ab."""
    leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    assert (await register(flow, event, people["max"])).status_code == 200
    anna_token, _ = await link_for(flow, event, people["paula"], data["companions"][0]["id"])
    ben_token, _ = await link_for(flow, event, people["paula"], data["companions"][1]["id"])
    poll = await create_poll(flow, leitung, event, voters="with_companions")
    code = poll["options"][0]["code"]
    for token in (anna_token, ben_token):
        assert (await vote(flow, event, poll, [code], token=token)).status_code == 403
    assert (await vote(flow, event, poll, [code], user=people["max"])).status_code == 200
    again = await vote(flow, event, poll, [code], user=people["max"], token=ben_token)
    assert again.status_code == 200 and again.json()["rights"][0]["for"] == "self"
    result = (await admin_poll(flow, leitung, event, poll))["result"]
    assert result["valid"] == 1


@pytest.mark.asyncio
async def test_parallel_votes_of_one_companion_are_one_vote(flow):
    leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    token, _ = await link_for(flow, event, people["paula"], data["companions"][0]["id"])
    anna = await claim_as(flow, event, token, "anna")
    poll = await create_poll(flow, leitung, event, voters="with_companions")
    codes = [option["code"] for option in poll["options"]]
    results = await asyncio.gather(*(vote(flow, event, poll, [codes[index % 2]], user=anna) for index in range(4)))
    assert all(response.status_code in (200, 409) for response in results)
    assert await flow.db.event_poll_votes.count_documents({"poll_id": poll["id"]}) == 1


@pytest.mark.asyncio
async def test_a_removed_companion_stops_counting(flow):
    leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    anna, ben = data["companions"]
    anna_account = await claim_as(flow, event, (await link_for(flow, event, people["paula"], anna["id"]))[0], "anna")
    ben_account = await claim_as(flow, event, (await link_for(flow, event, people["paula"], ben["id"]))[0], "ben")
    poll = await create_poll(flow, leitung, event, voters="with_companions")
    code = poll["options"][0]["code"]
    assert (await vote(flow, event, poll, [code], user=anna_account)).status_code == 200
    assert (await vote(flow, event, poll, [code], user=ben_account)).status_code == 200
    flow.act_as(people["paula"])
    await flow.patch(f"/api/events/{event['id']}/registrations/me", json={"companions": [{"id": anna["id"], "name": anna["name"]}]})
    assert await flow.db.event_poll_votes.count_documents({"voter_key": f"companion:{ben['id']}"}) == 0
    assert (await vote(flow, event, poll, [code], user=ben_account)).status_code == 403
    admin = await admin_poll(flow, leitung, event, poll)
    assert admin["voters_count"] == 1 and admin["eligible_count"] == 2


@pytest.mark.asyncio
async def test_a_waitlisted_registration_gives_no_vote_to_its_companions(flow):
    leitung, event, people = await setup(flow, max_participants=1)
    assert (await register(flow, event, people["max"])).status_code == 200
    data = await paula_with_guests(flow, event, people["paula"])
    assert data["status"] == "waitlist"
    token, _ = await link_for(flow, event, people["paula"], data["companions"][0]["id"])
    poll = await create_poll(flow, leitung, event, voters="with_companions")
    assert (await as_link(flow, event, token)).status_code == 200
    anna = await claim_as(flow, event, token, "anna")
    refused = await vote(flow, event, poll, [poll["options"][0]["code"]], user=anna)
    assert refused.status_code == 403 and "Warteliste" in refused.json()["detail"]


@pytest.mark.asyncio
async def test_review_p9_one_account_one_vote_across_registrations(flow):
    """P9: X verknüpft bei Paula, Paula meldet sich ab, X verknüpft bei Max. X sieht das Event ohne Link (der tote Link
    aus Paulas Anmeldung verdeckt nichts), und wird Paula wieder aktiviert, zählt X trotzdem nur einmal."""
    leitung, event, people = await setup(flow)
    paula = await paula_with_guests(flow, event, people["paula"])
    max_reg = (await register(flow, event, people["max"], [{"name": "Gast X"}])).json()
    x = await claim_as(flow, event, (await link_for(flow, event, people["paula"], paula["companions"][0]["id"]))[0], "x")
    flow.act_as(people["paula"])
    cancelled = await flow.delete(f"/api/events/{event['id']}/registrations/me")
    assert cancelled.status_code == 200
    flow.act_as(x)
    assert (await flow.get(f"/api/events/{event['slug']}")).status_code == 403
    max_token, _ = await link_for(flow, event, people["max"], max_reg["companions"][0]["id"])
    flow.act_as(x)
    claim_as_again = await flow.post(f"/api/events/{event['id']}/companion/account", params={"access": max_token})
    assert claim_as_again.status_code == 200, claim_as_again.text
    flow.act_as(x)
    assert (await flow.get(f"/api/events/{event['slug']}")).status_code == 200
    flow.act_as(leitung)
    back = await flow.patch(f"/api/events/{event['id']}/registrations/{paula['id']}", json={"status": "registered"})
    assert back.status_code == 200, back.text
    poll = await create_poll(flow, leitung, event, voters="with_companions")
    assert poll["eligible_count"] == 3   # Paula, Max, X - X nur einmal
    assert (await vote(flow, event, poll, [poll["options"][0]["code"]], user=x)).status_code == 200
    assert (await vote(flow, event, poll, [poll["options"][1]["code"]], user=x)).status_code == 200
    assert await flow.db.event_poll_votes.count_documents({"poll_id": poll["id"], "user_id": x["id"]}) == 1


@pytest.mark.asyncio
async def test_an_account_in_two_lists_counts_once(flow):
    """Altbestand: dasselbe Konto als Begleitung in zwei laufenden Anmeldungen zählt bei der Abstimmung einmal."""
    from services import event_polls

    leitung, event, people = await setup(flow)
    x = await person(flow, "x")
    for name in ("paula", "max"):
        await flow.db.event_registrations.insert_one({
            "id": f"reg-{name}", "event_id": event["id"], "user_id": people[name]["id"], "status": "registered", "companion_count": 1,
            "seat_count": 2, "companions": [{"id": f"c-{name}", "name": "Gast X", "user_id": x["id"], "link_id": None}],
            "created_at": NOW.isoformat()})
    voters = await event_polls.active_voters(flow.db, event["id"])
    poll = {"voters": "with_companions"}
    assert len(voters.keys(poll)) == 3


@pytest.mark.asyncio
async def test_voters_setting_is_validated_and_frozen_after_the_end(flow):
    leitung, event, _people = await setup(flow)
    flow.act_as(leitung)
    bad = await flow.post(f"/api/admin/events/{event['id']}/polls",
                          json={"question": "Welche Bahn?", "options": [{"label": "A"}, {"label": "B"}], "voters": "alle"})
    assert bad.status_code == 400
    poll = await create_poll(flow, leitung, event)
    changed = await flow.patch(f"/api/admin/events/{event['id']}/polls/{poll['id']}", json={"voters": "with_companions"})
    assert changed.status_code == 200 and changed.json()["voters"] == "with_companions"
    done = await flow.post(f"/api/admin/events/{event['id']}/polls/{poll['id']}/close")
    assert done.status_code == 200
    late = await flow.patch(f"/api/admin/events/{event['id']}/polls/{poll['id']}", json={"voters": "registered"})
    assert late.status_code == 409


@pytest.mark.asyncio
async def test_review_p6_voters_stays_once_someone_voted(flow):
    leitung, event, people = await setup(flow)
    assert (await register(flow, event, people["max"])).status_code == 200
    poll = await create_poll(flow, leitung, event, voters="with_companions")
    assert (await vote(flow, event, poll, [poll["options"][0]["code"]], user=people["max"])).status_code == 200
    flow.act_as(leitung)
    refused = await flow.patch(f"/api/admin/events/{event['id']}/polls/{poll['id']}", json={"voters": "registered"})
    assert refused.status_code == 409 and "schon abgestimmt" in refused.json()["detail"]
    stored = await flow.db.event_polls.find_one({"id": poll["id"]}, {"_id": 0})
    assert stored["voters"] == "with_companions"
    # Andere Felder ohne „voters“ gehen weiter.
    renamed = await flow.patch(f"/api/admin/events/{event['id']}/polls/{poll['id']}", json={"question": "Welche Rodelbahn genau?"})
    assert renamed.status_code == 200


# --------------------------------------------------------------------------- Review: Spam, Verknüpfung, Ablauf
@pytest.mark.asyncio
async def test_review_p1_invites_are_not_a_spam_channel(flow, still_rate_limit_clock):
    """P1: Adresse wechseln und senden im Wechsel - früher 12 Mails, jetzt höchstens eine, dann 429."""
    _leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    anna, ben = data["companions"]
    statuses = []
    for round_no in range(12):
        flow.act_as(people["paula"])
        changed = await flow.patch(f"/api/events/{event['id']}/registrations/me", json={"companions": [
            {"id": anna["id"], "name": f"Gewinnspiel {round_no}", "email": f"ziel{round_no % 2}@fremd-test.at"},
            {"id": ben["id"], "name": "Gast Ben"}]})
        assert changed.status_code == 200
        response = await flow.post(f"/api/events/{event['id']}/registrations/me/companions/{anna['id']}/link", json={"send_mail": True})
        statuses.append(response.status_code)
    assert statuses.count(200) == 1 and 429 in statuses
    assert await flow.db.mail_jobs.count_documents({"template_key": "event_companion_invite"}) == 1


@pytest.mark.asyncio
async def test_invites_per_companion_and_per_day_are_capped(flow, monkeypatch, still_rate_limit_clock):
    from routes import event_companion_routes
    from services import event_companions

    _leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    anna = data["companions"][0]
    moment = [NOW]
    monkeypatch.setattr(event_companions, "now_utc", lambda: moment[0])
    sent = []
    for step in range(event_companions.INVITE_MAX + 1):
        moment[0] = NOW + timedelta(minutes=11 * step)
        flow.act_as(people["paula"])
        sent.append((await flow.post(f"/api/events/{event['id']}/registrations/me/companions/{anna['id']}/link", json={"send_mail": True})).status_code)
    assert sent == [200] * event_companions.INVITE_MAX + [429]
    # Je Konto und Tag: über alle Begleitungen.
    monkeypatch.setattr(event_companion_routes, "INVITES_PER_DAY", 0)
    ben = data["companions"][1]
    flow.act_as(people["paula"])
    await flow.patch(f"/api/events/{event['id']}/registrations/me", json={"companions": [
        {"id": anna["id"], "name": anna["name"], "email": anna["email"]}, {"id": ben["id"], "name": "Gast Ben", "email": "ben@gast-test.at"}]})
    refused = await flow.post(f"/api/events/{event['id']}/registrations/me/companions/{ben['id']}/link", json={"send_mail": True})
    assert refused.status_code == 429


@pytest.mark.asyncio
async def test_links_without_mail_are_capped_too(flow, monkeypatch, still_rate_limit_clock):
    from routes import event_companion_routes

    monkeypatch.setattr(event_companion_routes, "LINKS_PER_DAY", 3)
    _leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    flow.act_as(people["paula"])
    codes = [(await flow.post(f"/api/events/{event['id']}/registrations/me/companions/{data['companions'][0]['id']}/link", json={})).status_code
             for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    assert await flow.db.access_links.count_documents({"purpose": "companion"}) == 3


@pytest.mark.asyncio
async def test_no_invite_without_a_confirmed_address(flow):
    _leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    people["paula"]["email_verified"] = False
    flow.act_as(people["paula"])
    response = await flow.post(f"/api/events/{event['id']}/registrations/me/companions/{data['companions'][0]['id']}/link", json={"send_mail": True})
    assert response.status_code == 403 and "Bestätige" in response.json()["detail"]
    assert await flow.db.mail_jobs.count_documents({"template_key": "event_companion_invite"}) == 0


@pytest.mark.asyncio
async def test_review_p2_a_taken_companion_can_be_won_back(flow):
    """P2: Ein fremdes Konto verknüpft Annas weitergegebenen Link zuerst. Paula löst die Verknüpfung, Anna bekommt einen
    neuen Link; ein neuer Link mit ``unlink_account`` löst sie gleich mit, ohne erbt er das Konto."""
    leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    anna = data["companions"][0]
    token, _ = await link_for(flow, event, people["paula"], anna["id"])
    fremd = people["fremd"]
    flow.act_as(fremd)
    taken = await flow.post(f"/api/events/{event['id']}/companion/account", params={"access": token})
    assert taken.status_code == 200
    bound, _ = await link_for(flow, event, people["paula"], anna["id"])
    assert (await as_link(flow, event, bound)).status_code == 403          # ohne Lösen: gilt nur mit dem Konto
    flow.act_as(people["paula"])
    freed = await flow.delete(f"/api/events/{event['id']}/registrations/me/companions/{anna['id']}/account")
    assert freed.status_code == 200 and freed.json()["account_linked"] is False
    flow.act_as(fremd)
    assert (await flow.get(f"/api/events/{event['slug']}")).status_code == 403
    fresh, _ = await link_for(flow, event, people["paula"], anna["id"])
    assert (await as_link(flow, event, fresh)).status_code == 200
    # Noch einmal übernommen - diesmal löst der neue Link die Verknüpfung gleich mit.
    flow.act_as(fremd)
    done = await flow.post(f"/api/events/{event['id']}/companion/account", params={"access": fresh})
    assert done.status_code == 200
    again, body = await link_for(flow, event, people["paula"], anna["id"], unlink_account=True)
    assert (await as_link(flow, event, again)).status_code == 200
    flow.act_as(fremd)
    assert (await flow.get(f"/api/events/{event['slug']}")).status_code == 403
    # Die Leitung kann es auch.
    done = await flow.post(f"/api/events/{event['id']}/companion/account", params={"access": again})
    assert done.status_code == 200
    flow.act_as(leitung)
    by_lead = await flow.delete(f"/api/events/{event['id']}/registrations/{data['id']}/companions/{anna['id']}/account")
    assert by_lead.status_code == 200
    flow.act_as(fremd)
    assert (await flow.get(f"/api/events/{event['slug']}")).status_code == 403
    flow.act_as(people["max"])
    foreign = await flow.delete(f"/api/events/{event['id']}/registrations/me/companions/{anna['id']}/account")
    assert foreign.status_code == 404


@pytest.mark.asyncio
async def test_review_p5_cancel_ends_links_for_good(flow):
    """P5: Storno und Wiederaufnahme durch die Leitung, Absage und Rücknahme - der alte Link bleibt tot."""
    leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    token, _ = await link_for(flow, event, people["paula"], data["companions"][0]["id"])
    flow.act_as(leitung)
    done = await flow.patch(f"/api/events/{event['id']}/registrations/{data['id']}", json={"status": "cancelled"})
    assert done.status_code == 200
    done = await flow.patch(f"/api/events/{event['id']}/registrations/{data['id']}", json={"status": "registered"})
    assert done.status_code == 200
    assert (await as_link(flow, event, token)).status_code == 403
    fresh, _ = await link_for(flow, event, people["paula"], data["companions"][0]["id"])
    assert (await as_link(flow, event, fresh)).status_code == 200
    flow.act_as(leitung)
    done = await flow.patch(f"/api/events/{event['id']}", json={"status": "cancelled"})
    assert done.status_code == 200
    assert await flow.db.access_links.count_documents({"purpose": "companion", "is_active": True}) == 0
    stored = await flow.db.event_registrations.find_one({"id": data["id"]}, {"_id": 0})
    assert all(item["link_id"] is None and item["user_id"] is None for item in stored["companions"])


@pytest.mark.asyncio
async def test_review_p7_removing_reads_the_list_under_the_lock(flow):
    """P7: Entfernen und Hinzufügen gleichzeitig - jede Änderung liest die Liste unter der Platzsperre frisch, keine geht
    verloren (früher schrieb das Entfernen die vorher gelesene Liste zurück)."""
    leitung, event, people = await setup(flow, max_companions_per_registration=3)
    data = await paula_with_guests(flow, event, people["paula"])
    anna, ben = data["companions"]
    flow.act_as(leitung)
    removed, added = await asyncio.gather(
        flow.delete(f"/api/events/{event['id']}/registrations/{data['id']}/companions/{ben['id']}"),
        flow.post(f"/api/events/{event['id']}/registrations/{data['id']}/companions", json={"name": "Gast Neu"}))
    assert removed.status_code == 200 and added.status_code == 200, (removed.text, added.text)
    stored = await flow.db.event_registrations.find_one({"id": data["id"]}, {"_id": 0})
    assert sorted(item["name"] for item in stored["companions"]) == ["Gast Anna", "Gast Neu"]
    assert stored["companion_count"] == 2 and stored["seat_count"] == 3


@pytest.mark.asyncio
async def test_review_p8_export_shows_companions_without_foreign_ids(flow):
    _leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    token, _ = await link_for(flow, event, people["paula"], data["companions"][0]["id"])
    fremd = await claim_as(flow, event, token, "x")
    flow.act_as(people["paula"])
    export = (await flow.get("/api/dsgvo/export-my-data")).json()
    text = names_in(export["event_registrations"])
    assert "Gast Anna" in text and fremd["id"] not in text and "link_id" not in text
    assert export["event_registrations"][0]["companions"][0]["account_linked"] is True


@pytest.mark.asyncio
async def test_review_p10_links_expire_a_week_after_the_event(flow, monkeypatch):
    from services import access_links

    _leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    token, body = await link_for(flow, event, people["paula"], data["companions"][0]["id"])
    assert body["expires_at"].startswith((datetime.fromisoformat(PARTY) + timedelta(days=7)).date().isoformat())
    monkeypatch.setattr(access_links, "now_utc", lambda: datetime.fromisoformat(PARTY) + timedelta(days=8))
    assert (await as_link(flow, event, token)).status_code == 403


@pytest.mark.asyncio
async def test_the_sent_invite_keeps_no_token_and_goes_with_the_companion(flow, monkeypatch):
    from services import mail_queue

    leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    anna = data["companions"][0]
    token, _ = await link_for(flow, event, people["paula"], anna["id"], send_mail=True)
    job = await flow.db.mail_jobs.find_one({"template_key": "event_companion_invite"}, {"_id": 0})
    assert token in job["html"] and job["meta"]["companion_id"] == anna["id"] and job["meta"]["companion_event_id"] == event["id"]

    async def settings():
        return {"enabled": True, "provider": "smtp"}

    async def dispatch(*_args, **_kwargs):
        return "msg-1"

    monkeypatch.setattr(mail_queue, "get_mail_settings", settings)
    monkeypatch.setattr(mail_queue, "_dispatch", dispatch)
    await mail_queue._try_send_job(job)
    sent = await flow.db.mail_jobs.find_one({"id": job["id"]}, {"_id": 0})
    assert sent["status"] == "sent" and token not in sent["html"]
    log = await flow.db.email_logs.find_one({"companion_id": anna["id"]}, {"_id": 0})
    assert log and log["companion_event_id"] == event["id"]
    # Entfernen nimmt Warteschlange und Versandlog der Begleitung mit.
    flow.act_as(leitung)
    removed = await flow.delete(f"/api/events/{event['id']}/registrations/{data['id']}/companions/{anna['id']}")
    assert removed.status_code == 200
    assert await flow.db.mail_jobs.count_documents({"meta.companion_id": anna["id"]}) == 0
    assert await flow.db.email_logs.count_documents({"companion_id": anna["id"]}) == 0


@pytest.mark.asyncio
async def test_event_deletion_takes_invite_copies(flow):
    leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    await link_for(flow, event, people["paula"], data["companions"][0]["id"], send_mail=True)
    flow.act_as(people["paula"])
    done = await flow.delete(f"/api/events/{event['id']}/registrations/me")
    assert done.status_code == 200
    flow.act_as(leitung)
    done = await flow.delete(f"/api/events/{event['id']}")
    assert done.status_code == 200
    assert await flow.db.mail_jobs.count_documents({"template_key": "event_companion_invite"}) == 0


@pytest.mark.asyncio
async def test_the_lead_adds_a_companion_at_the_door(flow):
    leitung, event, people = await setup(flow, max_participants=4)
    data = (await register(flow, event, people["paula"], [{"name": "Gast Anna"}])).json()
    flow.act_as(leitung)
    added = await flow.post(f"/api/events/{event['id']}/registrations/{data['id']}/companions", json={"name": "Gast Neu"})
    assert added.status_code == 200, added.text
    assert added.json()["companion_count"] == 2 and added.json()["seat_count"] == 3
    assert [item["name"] for item in added.json()["companions"]] == ["Gast Anna", "Gast Neu"]
    empty = await flow.post(f"/api/events/{event['id']}/registrations/{data['id']}/companions", json={"name": " "})
    assert empty.status_code == 400
    too_many = await flow.post(f"/api/events/{event['id']}/registrations/{data['id']}/companions", json={"name": "Gast Drei"})
    assert too_many.status_code == 400 and "Maximal 2" in too_many.json()["detail"]
    legacy = (await register(flow, event, people["max"], companion_count=1)).json()
    flow.act_as(leitung)
    refused = await flow.post(f"/api/events/{event['id']}/registrations/{legacy['id']}/companions", json={"name": "Gast X"})
    assert refused.status_code == 409
    flow.act_as(people["fremd"])
    done = await flow.post(f"/api/events/{event['id']}/registrations/{data['id']}/companions", json={"name": "Gast Y"})
    assert done.status_code == 403


@pytest.mark.asyncio
async def test_the_lead_add_respects_free_seats(flow):
    leitung, event, people = await setup(flow, max_participants=2)
    data = (await register(flow, event, people["paula"], [{"name": "Gast Anna"}])).json()
    flow.act_as(leitung)
    full = await flow.post(f"/api/events/{event['id']}/registrations/{data['id']}/companions", json={"name": "Gast Neu"})
    assert full.status_code == 400 and "Kapazität" in full.json()["detail"]


# --------------------------------------------------------------------------- Datenschutz
@pytest.mark.asyncio
async def test_public_lists_never_show_companions(flow):
    _leitung, event, people = await setup(flow, visibility="public")
    await paula_with_guests(flow, event, people["paula"])
    for viewer in (None, people["fremd"]):
        flow.act_as(viewer)
        body = (await flow.get(f"/api/events/{event['slug']}")).json()
        assert body["registrations"], "Teilnehmerliste ist öffentlich"
        text = names_in(body)
        assert "Gast Anna" not in text and "Gast Ben" not in text and "anna@gast-test.at" not in text
        assert all("companions" not in row for row in body["registrations"])
        ics = await flow.get(f"/api/calendar/events/{event['slug']}.ics")
        assert "Gast Anna" not in ics.text


@pytest.mark.asyncio
async def test_the_lead_sees_names_in_the_list_the_door_and_the_csv(flow):
    leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    flow.act_as(leitung)
    admin = (await flow.get(f"/api/events/{event['id']}/registrations")).json()["registrations"]
    assert [item["name"] for item in admin[0]["companions"]] == ["Gast Anna", "Gast Ben"]
    lead = (await flow.get(f"/api/events/{event['slug']}/lead", params={"filter": "all"})).json()
    row = next(item for item in lead["registrations"] if item["id"] == data["id"])
    assert [item["name"] for item in row["companions"]] == ["Gast Anna", "Gast Ben"]
    assert "anna@gast-test.at" not in names_in(lead)
    detail = (await flow.get(f"/api/events/{event['slug']}/lead/registrations/{data['id']}")).json()
    assert detail["companions"][0]["email_masked"] and "anna@gast-test.at" not in names_in(detail)
    csv_text = (await flow.get(f"/api/events/{event['slug']}/lead/export.csv")).text
    assert "Begleitung (Namen)" in csv_text and "Gast Anna, Gast Ben" in csv_text and "anna@gast-test.at" not in csv_text
    # Die Zahl allein ändert die Leitung bei Namen nicht.
    response = await flow.patch(f"/api/events/{event['id']}/registrations/{data['id']}", json={"companion_count": 1})
    assert response.status_code == 409 and "einzeln" in response.json()["detail"]


@pytest.mark.asyncio
async def test_event_deletion_takes_companions_and_their_links(flow):
    leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    await link_for(flow, event, people["paula"], data["companions"][0]["id"])
    flow.act_as(people["paula"])
    done = await flow.delete(f"/api/events/{event['id']}/registrations/me")
    assert done.status_code == 200
    flow.act_as(leitung)
    response = await flow.delete(f"/api/events/{event['id']}")
    assert response.status_code == 200, response.text
    assert await flow.db.event_registrations.count_documents({"event_id": event["id"]}) == 0
    assert await flow.db.access_links.count_documents({"purpose": "companion", "target_id": event["id"]}) == 0


@pytest.mark.asyncio
async def test_account_erasure_of_the_registrant_takes_her_companions(flow):
    from services import account_erasure

    leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    token, _ = await link_for(flow, event, people["paula"], data["companions"][0]["id"])
    poll = await create_poll(flow, leitung, event, voters="with_companions")
    anna = await claim_as(flow, event, token, "anna")
    voted = await vote(flow, event, poll, [poll["options"][0]["code"]], user=anna)
    assert voted.status_code == 200
    await account_erasure.erase_related(flow.db, people["paula"], NOW.isoformat())
    stored = await flow.db.event_registrations.find_one({"id": data["id"]}, {"_id": 0})
    assert stored["companion_count"] == 2 and len(stored["companions"]) == 2
    assert all(item["name"] == "Begleitung" and item["email"] is None for item in stored["companions"])
    assert "Gast Anna" not in names_in(stored) and "anna@gast-test.at" not in names_in(stored)
    assert (await as_link(flow, event, token)).status_code == 403
    assert await flow.db.event_poll_votes.count_documents({"poll_id": poll["id"]}) == 0


@pytest.mark.asyncio
async def test_account_erasure_of_a_companion_detaches_her(flow):
    from services import account_erasure

    _leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    token, _ = await link_for(flow, event, people["paula"], data["companions"][0]["id"])
    anna = await person(flow, "anna")
    flow.act_as(anna)
    done = await flow.post(f"/api/events/{event['id']}/companion/account", params={"access": token})
    assert done.status_code == 200
    await account_erasure.erase_related(flow.db, anna, NOW.isoformat())
    stored = await flow.db.event_registrations.find_one({"id": data["id"]}, {"_id": 0})
    assert stored["companion_count"] == 2
    assert stored["companions"][0]["user_id"] is None and stored["companions"][0]["name"] == "Begleitung"
    assert stored["companions"][1]["name"] == "Gast Ben"
    flow.act_as(anna)
    assert (await flow.get(f"/api/events/{event['slug']}")).status_code == 403


@pytest.mark.asyncio
async def test_the_export_names_companions_for_both_sides(flow):
    _leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    token, _ = await link_for(flow, event, people["paula"], data["companions"][0]["id"])
    flow.act_as(people["paula"])
    export = (await flow.get("/api/dsgvo/export-my-data")).json()
    regs = export["event_registrations"]
    assert [item["name"] for item in regs[0]["companions"]] == ["Gast Anna", "Gast Ben"]
    anna = await person(flow, "anna")
    flow.act_as(anna)
    done = await flow.post(f"/api/events/{event['id']}/companion/account", params={"access": token})
    assert done.status_code == 200
    mine = (await flow.get("/api/dsgvo/export-my-data")).json()["event_companions"]
    assert [item["name"] for item in mine] == ["Gast Anna"] and mine[0]["event_id"] == event["id"]
    assert "Gast Ben" not in names_in(mine)


@pytest.mark.asyncio
async def test_names_go_after_the_retention_period_once_the_event_is_over(flow):
    from services.event_companions import purge_expired

    leitung, event, people = await setup(flow)
    past = await make_event(flow, leitung, name="Herbst-LAN", start_date=(NOW - timedelta(days=400)).isoformat(), status="completed")
    data = await paula_with_guests(flow, event, people["paula"])
    old = {"id": "reg-alt", "event_id": past["id"], "user_id": people["paula"]["id"], "status": "checked_in", "companion_count": 2,
           "seat_count": 3, "companions": [{"id": "c1", "name": "Gast Alt"}, {"id": "c2", "name": "Gast Älter", "email": "alt@gast-test.at"}],
           "created_at": (NOW - timedelta(days=420)).isoformat()}
    await flow.db.event_registrations.insert_one(dict(old))
    cutoff = (NOW - timedelta(days=365)).isoformat()
    assert await purge_expired(flow.db, cutoff, NOW.isoformat()) == 1
    gone = await flow.db.event_registrations.find_one({"id": old["id"]}, {"_id": 0})
    kept = await flow.db.event_registrations.find_one({"id": data["id"]}, {"_id": 0})
    assert all(item["name"] == "Begleitung" for item in gone["companions"]) and gone["companion_count"] == 2
    assert kept["companions"][0]["name"] == "Gast Anna"
    assert await purge_expired(flow.db, cutoff, NOW.isoformat()) == 0


# --------------------------------------------------------------------------- Nachprüfung N1, N4
@pytest.mark.asyncio
@pytest.mark.parametrize("enabled, status", [(False, "skipped")])
async def test_n1_a_skipped_invite_is_redacted_too(flow, monkeypatch, enabled, status):
    from services import mail_queue

    _leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    token, _ = await link_for(flow, event, people["paula"], data["companions"][0]["id"], send_mail=True)
    job = await flow.db.mail_jobs.find_one({"template_key": "event_companion_invite"}, {"_id": 0})

    async def settings():
        return {"enabled": enabled, "provider": "smtp"}

    monkeypatch.setattr(mail_queue, "get_mail_settings", settings)
    await mail_queue._try_send_job(job)
    stored = await flow.db.mail_jobs.find_one({"id": job["id"]}, {"_id": 0})
    assert stored["status"] == status and token not in stored["html"] and stored["redacted"] is True


@pytest.mark.asyncio
async def test_n1_a_redacted_invite_is_never_retried(flow, monkeypatch):
    from services import mail_queue

    _leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    await link_for(flow, event, people["paula"], data["companions"][0]["id"], send_mail=True)
    job = await flow.db.mail_jobs.find_one({"template_key": "event_companion_invite"}, {"_id": 0})
    await flow.db.mail_jobs.update_one({"id": job["id"]}, {"$set": {"attempts": mail_queue.MAX_ATTEMPTS - 1}})
    job = await flow.db.mail_jobs.find_one({"id": job["id"]}, {"_id": 0})

    async def settings():
        return {"enabled": True, "provider": "smtp"}

    async def broken(*_args, **_kwargs):
        raise RuntimeError("550 user unknown")

    async def notify(*_args, **_kwargs):
        return None

    from services import ops_alerts

    monkeypatch.setattr(mail_queue, "get_mail_settings", settings)
    monkeypatch.setattr(mail_queue, "_dispatch", broken)
    monkeypatch.setattr(ops_alerts, "notify", notify)
    await mail_queue._try_send_job(job)
    failed = await flow.db.mail_jobs.find_one({"id": job["id"]}, {"_id": 0})
    assert failed["status"] == "failed" and failed["redacted"] is True
    assert await mail_queue.retry_failed_jobs() == 0
    flow.act_as(await flow.add_user(role="club_admin", name="system"))
    refused = await flow.post(f"/api/settings/mail-queue/{job['id']}/retry")
    assert refused.status_code == 409 and "neuen Link erzeugen" in refused.json()["detail"]
    assert (await flow.db.mail_jobs.find_one({"id": job["id"]}, {"_id": 0}))["status"] == "failed"


@pytest.mark.asyncio
async def test_n4_limits_count_only_what_is_created(flow, monkeypatch, still_rate_limit_clock):
    from routes import event_companion_routes

    monkeypatch.setattr(event_companion_routes, "LINKS_PER_DAY", 1)
    leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    anna = data["companions"][0]
    # Eine Mail zählt als Mail, nicht zusätzlich als Link.
    await link_for(flow, event, people["paula"], anna["id"], send_mail=True)
    # Gescheiterte Aufrufe zählen nicht: das Event ist kurz archiviert, der Link scheitert (409) - zweimal.
    await flow.db.events.update_one({"id": event["id"]}, {"$set": {"status": "archived"}})
    flow.act_as(people["paula"])
    for _ in range(2):
        refused = await flow.post(f"/api/events/{event['id']}/registrations/me/companions/{anna['id']}/link", json={})
        assert refused.status_code == 409
    await flow.db.events.update_one({"id": event["id"]}, {"$set": {"status": "registration_open"}})
    created = await flow.post(f"/api/events/{event['id']}/registrations/me/companions/{anna['id']}/link", json={})
    assert created.status_code == 200, created.text
    capped = await flow.post(f"/api/events/{event['id']}/registrations/me/companions/{anna['id']}/link", json={})
    assert capped.status_code == 429
