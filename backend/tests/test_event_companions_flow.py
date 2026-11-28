"""Begleitpersonen mit Namen, Zugang und Stimme (#2615).

- Bei der Anmeldung stehen Begleitpersonen mit Namen (Pflicht) und freiwillig mit Mail. Die Zahl ``companion_count``
  bleibt und ist immer die Länge der Liste - Plätze, Preis und Warteliste rechnen weiter mit ihr. Ohne Liste gilt die
  Zahl allein wie bisher (Altbestand, Discord, App).
- Zugang: ein persönlicher Link (ein Zugangslink mit Zweck ``companion``) oder das Konto, das die Begleitung selbst
  verknüpft. Nur dieses Event; er endet mit dem Abmelden der anmeldenden Person, dem Entfernen der Begleitung oder einem
  neuen Link.
- Abstimmen: je Abstimmung einstellbar (``voters``); eine Stimme je Begleitperson, über Konto oder Link.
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
@pytest.mark.asyncio
async def test_companions_vote_only_where_the_poll_allows_it(flow):
    leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    token, _ = await link_for(flow, event, people["paula"], data["companions"][0]["id"])
    members_only = await create_poll(flow, leitung, event)
    with_guests = await create_poll(flow, leitung, event, voters="with_companions", question="Garage oder Garten?")
    assert members_only["eligible_count"] == 1 and with_guests["eligible_count"] == 3
    refused = await vote(flow, event, members_only, [members_only["options"][0]["code"]], token=token)
    assert refused.status_code == 403 and "Angemeldeten selbst" in refused.json()["detail"]
    code = with_guests["options"][1]["code"]
    accepted = await vote(flow, event, with_guests, [code], token=token)
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["rights"][0]["for"] == "companion" and accepted.json()["rights"][0]["state"] == "used"
    changed = await vote(flow, event, with_guests, [with_guests["options"][0]["code"]], token=token)
    assert changed.status_code == 200
    rows = await flow.db.event_poll_votes.find({"poll_id": with_guests["id"]}, {"_id": 0}).to_list(10)
    assert len(rows) == 1 and rows[0]["voter_key"] == f"companion:{data['companions'][0]['id']}" and rows[0]["user_id"] is None
    flow.act_as(leitung)
    admin = (await flow.get(f"/api/admin/events/{event['id']}/polls")).json()
    guests = next(item for item in admin if item["id"] == with_guests["id"])
    assert guests["voters_count"] == 1 and guests["result"]["valid"] == 1
    # Ohne Link und ohne Konto: 401 wie bisher; ein fremder Link: 403.
    assert (await vote(flow, event, with_guests, [code])).status_code == 401
    assert (await vote(flow, event, with_guests, [code], token="erfunden")).status_code == 403


@pytest.mark.asyncio
async def test_parallel_votes_of_one_companion_are_one_vote(flow):
    leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    token, _ = await link_for(flow, event, people["paula"], data["companions"][0]["id"])
    poll = await create_poll(flow, leitung, event, voters="with_companions")
    codes = [option["code"] for option in poll["options"]]
    results = await asyncio.gather(*(vote(flow, event, poll, [codes[index % 2]], token=token) for index in range(4)))
    assert all(response.status_code in (200, 409) for response in results)
    assert await flow.db.event_poll_votes.count_documents({"poll_id": poll["id"]}) == 1


@pytest.mark.asyncio
async def test_a_removed_or_cancelled_companion_stops_counting(flow):
    leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    anna, ben = data["companions"]
    anna_token, _ = await link_for(flow, event, people["paula"], anna["id"])
    ben_token, _ = await link_for(flow, event, people["paula"], ben["id"])
    poll = await create_poll(flow, leitung, event, voters="with_companions")
    code = poll["options"][0]["code"]
    assert (await vote(flow, event, poll, [code], token=anna_token)).status_code == 200
    assert (await vote(flow, event, poll, [code], token=ben_token)).status_code == 200
    flow.act_as(people["paula"])
    await flow.patch(f"/api/events/{event['id']}/registrations/me", json={"companions": [{"id": anna["id"], "name": anna["name"]}]})
    assert await flow.db.event_poll_votes.count_documents({"voter_key": f"companion:{ben['id']}"}) == 0
    assert (await vote(flow, event, poll, [code], token=ben_token)).status_code == 403
    flow.act_as(leitung)
    admin = next(item for item in (await flow.get(f"/api/admin/events/{event['id']}/polls")).json() if item["id"] == poll["id"])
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
    refused = await vote(flow, event, poll, [poll["options"][0]["code"]], token=token)
    assert refused.status_code == 403 and "Warteliste" in refused.json()["detail"]


@pytest.mark.asyncio
async def test_a_linked_account_votes_without_the_link_and_only_once(flow):
    leitung, event, people = await setup(flow)
    data = await paula_with_guests(flow, event, people["paula"])
    token, _ = await link_for(flow, event, people["paula"], data["companions"][0]["id"])
    poll = await create_poll(flow, leitung, event, voters="with_companions")
    code = poll["options"][0]["code"]
    assert (await vote(flow, event, poll, [code], token=token)).status_code == 200
    anna = await person(flow, "anna")
    flow.act_as(anna)
    done = await flow.post(f"/api/events/{event['id']}/companion/account", params={"access": token})
    assert done.status_code == 200
    response = await vote(flow, event, poll, [poll["options"][1]["code"]], user=anna)
    assert response.status_code == 200
    rows = await flow.db.event_poll_votes.find({"poll_id": poll["id"]}, {"_id": 0}).to_list(10)
    assert len(rows) == 1 and rows[0]["user_id"] == anna["id"] and rows[0]["choices"] == [poll["options"][1]["code"]]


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
    assert (await vote(flow, event, poll, [poll["options"][0]["code"]], token=token)).status_code == 200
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
