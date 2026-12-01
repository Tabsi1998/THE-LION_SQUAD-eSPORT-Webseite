"""Dienstplan (#2635, Stufe 2): Änderungswünsche - abgeben, Tausch mit Zusage, bestätigen (auch gleich eintragen) oder ablehnen mit
Antwort, zurückziehen, höchstens ein offener je Block, Rechte, Protokoll nur mit Kennungen, Kontolöschung, Auskunft und Frist für
Begründungen. Namen sind erfunden.

Das Event liegt zehn Tage voraus (alle Blöcke in der Zukunft). Listen aus der Datenbank werden nie nach ihrer Reihenfolge verglichen."""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402
from models import now_utc  # noqa: E402
from services import duty_requests, duty_time  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def person(flow, name: str, *, areas=(), role: str = "player", **fields) -> dict:
    user = await flow.add_user(role=role, name=name)
    extra = {"areas": list(areas), **fields}
    await flow.db.users.update_one({"id": user["id"]}, {"$set": extra})
    user.update(extra)
    return user


async def make_event(flow, *, days_ahead: int = 10, **extra) -> dict:
    start = (now_utc() + timedelta(days=days_ahead)).replace(hour=8, minute=0, second=0, microsecond=0)
    event = {"id": new_id(), "slug": f"sommerfest-{new_id()[:6]}", "name": "Sommerfest", "status": "scheduled", "visibility": "public",
             "start_date": start.isoformat(), "end_date": (start + timedelta(hours=12)).isoformat(), **extra}
    await flow.db.events.insert_one(dict(event))
    return event


def day_of(event: dict) -> str:
    return duty_time.event_days(event)[0]["date"]


def base(event: dict) -> str:
    return f"/api/admin/events/{event['id']}/duty"


def mine_url(event: dict) -> str:
    return f"/api/events/{event['slug']}/dienst"


async def ok(response, status: int = 200) -> dict:
    assert response.status_code == status, response.text
    return response.json()


async def shift(flow, event: dict, view: dict, user: dict, area: str, start: str, end: str, kind: str = "duty") -> dict:
    area_id = next(row["id"] for row in view["roster"]["areas"] if row["name"] == area)
    return await ok(await flow.post(f"{base(event)}/shifts", json={"version": view["roster"]["version"], "user_id": user["id"], "area_id": area_id,
                                                                    "kind": kind, "event_day": day_of(event), "start": start, "end": end}))


async def published_plan(flow, event: dict, lead: dict, anna: dict, ben: dict) -> dict:
    """Einlass und Bar; Anna 12–16 am Einlass mit Pause 14:00–14:30, Ben 16–20 an der Bar - veröffentlicht."""
    flow.act_as(lead)
    view = await ok(await flow.post(f"{base(event)}/areas", json={"version": 0, "name": "Einlass"}))
    view = await ok(await flow.post(f"{base(event)}/areas", json={"version": view["roster"]["version"], "name": "Bar"}))
    view = await shift(flow, event, view, anna, "Einlass", "12:00", "16:00")
    view = await shift(flow, event, view, anna, "Einlass", "14:00", "14:30", kind="break")
    view = await shift(flow, event, view, ben, "Bar", "16:00", "20:00")
    return await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))


def block_of(view: dict, user: dict, kind: str = "duty") -> dict:
    return next(row for row in view["shifts"] if row["user_id"] == user["id"] and row["kind"] == kind)


async def notes(flow, user: dict) -> list[dict]:
    return await flow.db.notifications.find({"user_id": user["id"], "kind": "duty_request"}, {"_id": 0}).to_list(50)


async def setup(flow):
    lead = await person(flow, "Lena Leitung", areas=["tournaments"])
    anna, ben = await person(flow, "Anna Helferin"), await person(flow, "Ben Theke")
    event = await make_event(flow)
    view = await published_plan(flow, event, lead, anna, ben)
    return lead, anna, ben, event, view


# ---------------------------------------------------------------- Andere Zeit, Bestätigen und gleich eintragen

@pytest.mark.asyncio
async def test_andere_zeit_bestaetigen_traegt_ein_und_sammelt_bis_zum_veroeffentlichen(flow):
    lead, anna, _ben, event, view = await setup(flow)
    own = block_of(view, anna)
    flow.act_as(anna)
    mine = await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": own["id"], "kind": "time", "start": "13:00", "end": "17:00",
                                                                          "reason": "Ich kann erst ab 13 Uhr."}))
    assert [(row["kind"], row["status"], row["wish_text"].split(" · ")[-1]) for row in mine["requests"]] == [("time", "open", "13:00–17:00")]
    again = await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": own["id"], "kind": "other", "reason": "Noch etwas"})
    assert again.status_code == 409 and "schon einen offenen Wunsch" in again.json()["detail"], "höchstens ein offener je Block"

    flow.act_as(lead)
    view = await ok(await flow.get(base(event)))
    assert view["requests_open"] == 1
    request = view["requests"][0]
    assert (request["name"], request["kind_label"], request["reason"], request["can_apply"]) == ("Anna Helferin", "Andere Zeit", "Ich kann erst ab 13 Uhr.", True)
    assert request["preset"] == {"event_day": day_of(event), "start": "13:00", "end": "17:00"}
    stale = await flow.post(f"{base(event)}/requests/{request['id']}/approve", json={"version": view["roster"]["version"] - 1, "apply": True})
    assert stale.status_code == 409, "eintragen nur mit dem gelesenen Stand"

    decided = await ok(await flow.post(f"{base(event)}/requests/{request['id']}/approve",
                                       json={"version": view["roster"]["version"], "apply": True, "answer": "Passt, danke!"}))
    assert decided["decided"] == {"applied": True, "dropped": []} and decided["requests_open"] == 0
    moved = block_of(decided, anna)
    assert (moved["start"], moved["end"], moved["state"]) == ("13:00", "17:00", "changed"), "eingetragen, aber noch nicht gemeldet"
    assert decided["pending"]["has_changes"] is True
    told = await notes(flow, anna)
    assert len(told) == 1 and told[0]["title"] == "Sommerfest: Dein Wunsch ist bestätigt" and "Passt, danke!" in told[0]["body"]
    assert "nächsten veröffentlichten Stand" in told[0]["body"] and told[0]["url"] == f"/dienst/{event['slug']}"

    flow.act_as(anna)
    mine = await ok(await flow.get(mine_url(event)))
    assert [(block["start"], block["end"]) for block in mine["mine"] if block["kind"] == "duty"] == [("12:00", "16:00")], \
        "„Mein Dienst“ zeigt bis zum Veröffentlichen den alten Stand"
    assert mine["requests"][0]["status"] == "approved" and mine["requests"][0]["answer"] == "Passt, danke!"
    audit = await flow.db.audit_logs.find({"action": {"$regex": "^duty.request"}}, {"_id": 0}).to_list(10)
    assert sorted(row["action"] for row in audit) == ["duty.request.approve", "duty.request.create"]
    assert all("Anna" not in str(row) and "13 Uhr" not in str(row) for row in audit), "im Protokoll nur Kennungen"


@pytest.mark.asyncio
async def test_ablehnen_nur_mit_antwort_und_zurueckziehen(flow):
    lead, anna, _ben, event, view = await setup(flow)
    own = block_of(view, anna)
    flow.act_as(anna)
    mine = await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": own["id"], "kind": "cannot", "reason": "Krank"}))
    request_id = mine["requests"][0]["id"]
    flow.act_as(lead)
    empty = await flow.post(f"{base(event)}/requests/{request_id}/reject", json={"answer": "  "})
    assert empty.status_code == 400 and "Antwort" in empty.json()["detail"]
    refused = await flow.post(f"{base(event)}/requests/{request_id}/approve", json={"apply": True, "version": 99})
    assert refused.status_code == 400 and "selbst" in refused.json()["detail"], "„kann nicht“ trägt die Leitung selbst ein"
    view = await ok(await flow.post(f"{base(event)}/requests/{request_id}/reject", json={"answer": "Bitte such dir eine Vertretung."}))
    assert view["requests"][0]["status"] == "rejected" and view["requests_open"] == 0
    assert (await notes(flow, anna))[0]["title"] == "Sommerfest: Dein Wunsch ist abgelehnt"
    twice = await flow.post(f"{base(event)}/requests/{request_id}/reject", json={"answer": "Nochmal"})
    assert twice.status_code == 409

    flow.act_as(anna)
    assert (await flow.post(f"{mine_url(event)}/wuensche/{request_id}/zurueckziehen")).status_code == 409, "erledigt ist erledigt"
    mine = await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": own["id"], "kind": "area",
                                                                          "area_id": view["roster"]["areas"][1]["id"]}))
    fresh = next(row for row in mine["requests"] if row["status"] == "open")
    mine = await ok(await flow.post(f"{mine_url(event)}/wuensche/{fresh['id']}/zurueckziehen"))
    assert sorted(row["status"] for row in mine["requests"]) == ["rejected", "withdrawn"]
    flow.act_as(lead)
    assert (await flow.post(f"{base(event)}/requests/{fresh['id']}/approve", json={})).status_code == 409


@pytest.mark.asyncio
async def test_anderer_bereich_bestaetigen_nimmt_die_pause_mit(flow):
    lead, anna, _ben, event, view = await setup(flow)
    own = block_of(view, anna)
    bar = view["roster"]["areas"][1]
    flow.act_as(anna)
    same = await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": own["id"], "kind": "area", "area_id": own["area_id"]})
    assert same.status_code == 400
    mine = await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": own["id"], "kind": "area", "area_id": bar["id"]}))
    flow.act_as(lead)
    view = await ok(await flow.get(base(event)))
    view = await ok(await flow.post(f"{base(event)}/requests/{mine['requests'][0]['id']}/approve", json={"version": view["roster"]["version"], "apply": True}))
    assert {row["kind"]: row["area_id"] for row in view["shifts"] if row["user_id"] == anna["id"]} == {"duty": bar["id"], "break": bar["id"]}


@pytest.mark.asyncio
async def test_pause_nur_andere_zeit_oder_sonstiges_und_vergangenes_nicht(flow):
    _lead, anna, ben, event, view = await setup(flow)
    pause = block_of(view, anna, "break")
    flow.act_as(anna)
    refused = await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": pause["id"], "kind": "cannot", "reason": "x"})
    assert refused.status_code == 400 and "Pause" in refused.json()["detail"]
    assert (await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": pause["id"], "kind": "time", "start": "15:00", "end": "15:30"})).status_code == 200
    foreign = await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, ben)["id"], "kind": "other", "reason": "x"})
    assert foreign.status_code == 404, "nur zu eigenen Blöcken"
    no_reason = await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, anna)["id"], "kind": "other"})
    assert no_reason.status_code == 400 and "worum es geht" in no_reason.json()["detail"]
    too_long = await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, anna)["id"], "kind": "other", "reason": "x" * 501})
    assert too_long.status_code == 422
    await flow.db.duty_shifts.update_one({"id": block_of(view, anna)["id"]}, {"$set": {"published.end_at": (now_utc() - timedelta(hours=1)).isoformat()}})
    past = await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, anna)["id"], "kind": "other", "reason": "x"})
    assert past.status_code == 409 and "vorbei" in past.json()["detail"]
    flow.act_as(None)
    assert (await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": pause["id"], "kind": "other", "reason": "x"})).status_code == 401


@pytest.mark.asyncio
async def test_abgesagtes_event_nimmt_keine_wuensche(flow):
    _lead, anna, _ben, event, view = await setup(flow)
    await flow.db.events.update_one({"id": event["id"]}, {"$set": {"status": "cancelled"}})
    flow.act_as(anna)
    refused = await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, anna)["id"], "kind": "other", "reason": "x"})
    assert refused.status_code == 409 and "abgesagt" in refused.json()["detail"]


# ---------------------------------------------------------------- Tausch

@pytest.mark.asyncio
async def test_tausch_erst_mit_zusage_dann_bestaetigen_tauscht_dienste_und_pausen(flow):
    lead, anna, ben, event, view = await setup(flow)
    anna_block, ben_block = block_of(view, anna), block_of(view, ben)
    flow.act_as(anna)
    mine = await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": anna_block["id"], "kind": "swap",
                                                                          "swap_shift_id": ben_block["id"], "reason": "Termin am Vormittag"}))
    request_id = mine["requests"][0]["id"]
    assert mine["requests"][0]["status"] == "partner" and mine["requests"][0]["partner_name"] == "Ben Theke"
    asked = await notes(flow, ben)
    assert [row["title"] for row in asked] == ["Sommerfest: Anna Helferin fragt nach einem Tausch"]
    assert "Termin am Vormittag" not in asked[0]["body"], "der Grund geht an die Leitung, nicht an die andere Person"

    flow.act_as(lead)
    early = await flow.post(f"{base(event)}/requests/{request_id}/approve", json={})
    assert early.status_code == 409 and "noch nicht zugesagt" in early.json()["detail"]
    view = await ok(await flow.get(base(event)))
    assert view["requests_open"] == 0 and view["requests"][0]["status"] == "partner"

    flow.act_as(ben)
    incoming = (await ok(await flow.get(mine_url(event))))["incoming"]
    assert [(row["from_name"], row["take_line"].split(" · ")[-1], row["give_line"].split(" · ")[-1]) for row in incoming] == [
        ("Anna Helferin", "Einlass", "Bar")]
    flow.act_as(anna)
    assert (await flow.post(f"{mine_url(event)}/wuensche/{request_id}/antwort", json={"accept": True})).status_code == 404, "nur die andere Person"
    flow.act_as(ben)
    after = await ok(await flow.post(f"{mine_url(event)}/wuensche/{request_id}/antwort", json={"accept": True}))
    assert after["incoming"] == []
    assert [row["title"] for row in await notes(flow, anna)] == ["Sommerfest: Ben Theke sagt Ja zum Tausch"]

    flow.act_as(lead)
    view = await ok(await flow.get(base(event)))
    assert view["requests_open"] == 1 and view["requests"][0]["can_apply"] is True and view["requests"][0]["can_self_change"] is False
    view = await ok(await flow.post(f"{base(event)}/requests/{request_id}/approve", json={"version": view["roster"]["version"], "apply": True}))
    owners = {(row["kind"], row["area_id"]): row["user_id"] for row in view["shifts"]}
    einlass, bar = view["roster"]["areas"][0]["id"], view["roster"]["areas"][1]["id"]
    assert owners == {("duty", einlass): ben["id"], ("break", einlass): ben["id"], ("duty", bar): anna["id"]}, \
        "die Pause im getauschten Dienst geht mit"
    assert sorted(row["title"] for row in await notes(flow, ben)) == ["Sommerfest: Anna Helferin fragt nach einem Tausch", "Sommerfest: Tausch bestätigt"]

    assert {row["name"]: row["kind"] for row in view["pending"]["people"]} == {"Anna Helferin": "changed", "Ben Theke": "changed"}
    published = await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    assert published["sent"]["recipients"] == 2
    flow.act_as(anna)
    assert [(b["start"], b["end"]) for b in (await ok(await flow.get(mine_url(event))))["mine"]] == [("16:00", "20:00")]


@pytest.mark.asyncio
async def test_tausch_abgelehnt_von_der_anderen_person_ist_erledigt(flow):
    _lead, anna, ben, event, view = await setup(flow)
    flow.act_as(anna)
    mine = await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, anna)["id"], "kind": "swap",
                                                                          "swap_shift_id": block_of(view, ben)["id"]}))
    request_id = mine["requests"][0]["id"]
    self_swap = await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, anna, "break")["id"], "kind": "swap",
                                                                      "swap_shift_id": block_of(view, anna)["id"]})
    assert self_swap.status_code == 400
    flow.act_as(ben)
    await ok(await flow.post(f"{mine_url(event)}/wuensche/{request_id}/antwort", json={"accept": False}))
    assert (await flow.post(f"{mine_url(event)}/wuensche/{request_id}/antwort", json={"accept": True})).status_code == 409
    flow.act_as(anna)
    mine = await ok(await flow.get(mine_url(event)))
    assert mine["requests"][0]["status"] == "declined"
    assert [row["title"] for row in await notes(flow, anna)] == ["Sommerfest: Ben Theke möchte nicht tauschen"]
    # Erledigt: ein neuer Wunsch zum selben Block geht wieder.
    assert (await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, anna)["id"], "kind": "other", "reason": "x"})).status_code == 200


# ---------------------------------------------------------------- Rechte und Plan

@pytest.mark.asyncio
async def test_nur_die_leitung_entscheidet(flow):
    _lead, anna, ben, event, view = await setup(flow)
    flow.act_as(anna)
    mine = await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, anna)["id"], "kind": "other", "reason": "x"}))
    request_id = mine["requests"][0]["id"]
    for other in (anna, ben, await person(flow, "Moderation", role="moderator"),
                  await person(flow, "Ohne Zwei-Faktor", areas=["club"], auth_mfa_verified=False)):
        flow.act_as(other)
        assert (await flow.post(f"{base(event)}/requests/{request_id}/approve", json={})).status_code == 403
        assert (await flow.post(f"{base(event)}/requests/{request_id}/reject", json={"answer": "Nein"})).status_code == 403
    flow.act_as(await person(flow, "Vorstand", areas=["club"]))
    view = await ok(await flow.post(f"{base(event)}/requests/{request_id}/approve", json={"answer": "Ich kümmere mich."}))
    assert view["requests"][0]["status"] == "approved" and view["requests"][0]["applied"] is False
    assert (await notes(flow, anna))[0]["body"].endswith("Antwort der Leitung: Ich kümmere mich.")


@pytest.mark.asyncio
async def test_weggefallener_block_nimmt_den_offenen_wunsch_mit(flow):
    lead, anna, _ben, event, view = await setup(flow)
    own = block_of(view, anna)
    flow.act_as(anna)
    await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": own["id"], "kind": "other", "reason": "x"}))
    flow.act_as(lead)
    view = await ok(await flow.get(base(event)))
    view = await ok(await flow.delete(f"{base(event)}/shifts/{own['id']}", params={"version": view["roster"]["version"]}))
    view = await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    assert view["requests"] == [] and view["requests_open"] == 0
    row = await flow.db.duty_requests.find_one({"user_id": anna["id"]}, {"_id": 0})
    assert row["status"] == "obsolete" and "open" not in row
    overview = {row["id"]: row for row in (await ok(await flow.get("/api/admin/duty-rosters")))["events"]}
    assert overview[event["id"]]["roster"]["requests_open"] == 0


@pytest.mark.asyncio
async def test_ueberblick_zaehlt_offene_wuensche(flow):
    lead, anna, ben, event, view = await setup(flow)
    for helper in (anna, ben):
        flow.act_as(helper)
        await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, helper)["id"], "kind": "other", "reason": "x"}))
    flow.act_as(lead)
    overview = {row["id"]: row for row in (await ok(await flow.get("/api/admin/duty-rosters")))["events"]}
    assert overview[event["id"]]["roster"]["requests_open"] == 2


# ---------------------------------------------------------------- Datenschutz

@pytest.mark.asyncio
async def test_auskunft_loeschung_und_frist_fuer_begruendungen(flow):
    lead, anna, ben, event, view = await setup(flow)
    flow.act_as(anna)
    await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, anna)["id"], "kind": "swap",
                                                                   "swap_shift_id": block_of(view, ben)["id"], "reason": "Arzttermin"}))
    export = (await flow.get("/api/dsgvo/export-my-data")).json()["duty_requests"]
    assert [(row["role"], row["reason"]) for row in export] == [("requester", "Arzttermin")]
    flow.act_as(ben)
    export = (await flow.get("/api/dsgvo/export-my-data")).json()["duty_requests"]
    assert [row["role"] for row in export] == ["swap_partner"]
    assert "Arzttermin" not in str(export) and anna["id"] not in str(export), "nichts von der anderen Person"

    # Ben löscht sein Konto: der offene Tausch ist erledigt, seine Kennung fällt heraus.
    assert (await flow.post("/api/dsgvo/anonymize-me")).status_code == 200
    row = await flow.db.duty_requests.find_one({"user_id": anna["id"]}, {"_id": 0})
    assert row["status"] == "obsolete" and row["swap_user_id"] is None and "open" not in row
    flow.act_as(anna)
    assert (await flow.post("/api/dsgvo/anonymize-me")).status_code == 200
    assert await flow.db.duty_requests.count_documents({}) == 0, "eigene Wünsche gehen samt Grund"


@pytest.mark.asyncio
async def test_frist_leert_grund_und_antwort_und_schliesst_offene(flow):
    old_end = (now_utc() - timedelta(days=31)).isoformat()
    fresh_end = (now_utc() - timedelta(days=2)).isoformat()
    # Je Wunsch ein eigener Block - echtes MongoDB lässt nur einen offenen je Block und Person zu.
    rows = [
        {"id": "alt-offen", "shift_id": "s-1", "user_id": "u-1", "block": {"end_at": old_end}, "reason": "Grund", "answer": "", "status": "open", "open": True},
        {"id": "alt-erledigt", "shift_id": "s-2", "user_id": "u-1", "block": {"end_at": old_end}, "reason": "Grund", "answer": "Antwort", "status": "rejected"},
        {"id": "frisch", "shift_id": "s-3", "user_id": "u-1", "block": {"end_at": fresh_end}, "reason": "Grund", "answer": "", "status": "open", "open": True},
    ]
    await flow.db.duty_requests.insert_many([dict(row) for row in rows])
    assert await duty_requests.purge_reasons(flow.db) >= 2
    stored = {row["id"]: row for row in await flow.db.duty_requests.find({}, {"_id": 0}).to_list(10)}
    assert (stored["alt-offen"]["status"], stored["alt-offen"]["reason"]) == ("obsolete", "")
    assert (stored["alt-erledigt"]["reason"], stored["alt-erledigt"]["answer"], stored["alt-erledigt"]["status"]) == ("", "", "rejected")
    assert (stored["frisch"]["reason"], stored["frisch"]["status"]) == ("Grund", "open")
    assert await duty_requests.purge_reasons(flow.db) == 0, "ein zweiter Lauf ändert nichts"


@pytest.mark.asyncio
async def test_eindeutiger_teilindex_ein_offener_wunsch_je_block_und_person(flow):
    """Auf echtem MongoDB (``init_indexes``): zwei offene Wünsche zu einem Block derselben Person gehen nicht, erledigte schon."""
    if not flow.real_mongo:
        pytest.skip("Indizes gibt es nur auf echtem MongoDB (FLOW_MONGO_URL)")
    from pymongo.errors import DuplicateKeyError

    await flow.db.duty_requests.insert_one({"id": "erst", "shift_id": "s-1", "user_id": "u-1", "status": "open", "open": True})
    with pytest.raises(DuplicateKeyError):
        await flow.db.duty_requests.insert_one({"id": "zweit", "shift_id": "s-1", "user_id": "u-1", "status": "partner", "open": True})
    await flow.db.duty_requests.insert_one({"id": "erledigt", "shift_id": "s-1", "user_id": "u-1", "status": "withdrawn"})
    await flow.db.duty_requests.insert_one({"id": "andere", "shift_id": "s-1", "user_id": "u-2", "status": "open", "open": True})
    assert await flow.db.duty_requests.count_documents({"shift_id": "s-1"}) == 3


@pytest.mark.asyncio
async def test_event_loeschen_nimmt_die_wuensche_mit(flow):
    _lead, anna, _ben, event, view = await setup(flow)
    flow.act_as(anna)
    await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, anna)["id"], "kind": "other", "reason": "x"}))
    from services import duty_roster

    await duty_roster.forget_event(flow.db, event["id"])
    assert await flow.db.duty_requests.count_documents({"event_id": event["id"]}) == 0


# ---------------------------------------------------------------- Review: Blöcke müssen noch so stehen wie beim Wunsch

async def swap_accepted(flow, event, view, anna, ben) -> str:
    flow.act_as(anna)
    mine = await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, anna)["id"], "kind": "swap",
                                                                          "swap_shift_id": block_of(view, ben)["id"]}))
    request_id = mine["requests"][0]["id"]
    flow.act_as(ben)
    await ok(await flow.post(f"{mine_url(event)}/wuensche/{request_id}/antwort", json={"accept": True}))
    return request_id


@pytest.mark.asyncio
async def test_tausch_ziel_inzwischen_verschoben_heisst_409_und_nichts_wird_eingetragen(flow):
    lead, anna, ben, event, view = await setup(flow)
    request_id = await swap_accepted(flow, event, view, anna, ben)
    flow.act_as(lead)
    view = await ok(await flow.get(base(event)))
    ben_block = block_of(view, ben)
    view = await ok(await flow.patch(f"{base(event)}/shifts/{ben_block['id']}", json={"version": view["roster"]["version"], "start": "18:00", "end": "22:00"}))
    before = sorted((row["id"], row["user_id"], row["start"]) for row in view["shifts"])
    refused = await flow.post(f"{base(event)}/requests/{request_id}/approve", json={"version": view["roster"]["version"], "apply": True})
    # Beim Tausch gibt es kein „selbst ändern“ (entschieden): ablehnen, dann kann die Person neu fragen.
    assert refused.status_code == 409
    assert refused.json()["detail"] == "Der Plan hat sich inzwischen geändert – bitte ablehnen, dann kann die Person neu fragen."
    after = await ok(await flow.get(base(event)))
    assert sorted((row["id"], row["user_id"], row["start"]) for row in after["shifts"]) == before
    assert after["requests"][0]["status"] == "open" and after["roster"]["version"] == view["roster"]["version"]
    assert after["requests"][0]["can_self_change"] is False


@pytest.mark.asyncio
async def test_tausch_wird_nur_eingetragen_bestaetigt_nie_ohne(flow):
    lead, anna, ben, event, view = await setup(flow)
    request_id = await swap_accepted(flow, event, view, anna, ben)
    flow.act_as(lead)
    refused = await flow.post(f"{base(event)}/requests/{request_id}/approve", json={"answer": "Passt"})
    assert refused.status_code == 400 and "Bestätigen und eintragen" in refused.json()["detail"]
    assert (await ok(await flow.get(base(event))))["requests"][0]["status"] == "open"


@pytest.mark.asyncio
async def test_eigener_block_inzwischen_verschoben_heisst_409(flow):
    lead, anna, _ben, event, view = await setup(flow)
    own = block_of(view, anna)
    flow.act_as(anna)
    mine = await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": own["id"], "kind": "area", "area_id": view["roster"]["areas"][1]["id"]}))
    flow.act_as(lead)
    view = await ok(await flow.get(base(event)))
    view = await ok(await flow.patch(f"{base(event)}/shifts/{own['id']}", json={"version": view["roster"]["version"], "start": "08:00", "end": "10:00"}))
    refused = await flow.post(f"{base(event)}/requests/{mine['requests'][0]['id']}/approve", json={"version": view["roster"]["version"], "apply": True})
    assert refused.status_code == 409 and refused.json()["detail"] == duty_requests.CHANGED


@pytest.mark.asyncio
async def test_zusage_zum_tausch_nur_solange_beide_bloecke_stehen_und_die_nachricht_nennt_die_zeiten(flow):
    lead, anna, ben, event, view = await setup(flow)
    flow.act_as(anna)
    mine = await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, anna)["id"], "kind": "swap",
                                                                          "swap_shift_id": block_of(view, ben)["id"]}))
    request_id = mine["requests"][0]["id"]
    flow.act_as(lead)
    view = await ok(await flow.get(base(event)))
    own = block_of(view, anna)
    moved = await ok(await flow.patch(f"{base(event)}/shifts/{own['id']}", json={"version": view["roster"]["version"], "start": "11:00", "end": "15:00"}))
    flow.act_as(ben)
    refused = await flow.post(f"{mine_url(event)}/wuensche/{request_id}/antwort", json={"accept": True})
    assert refused.status_code == 409 and "geändert" in refused.json()["detail"]
    # Zurück auf den alten Stand: dann geht die Zusage, und die Bestätigung nennt die eingetragenen Zeiten.
    flow.act_as(lead)
    await ok(await flow.patch(f"{base(event)}/shifts/{own['id']}", json={"version": moved["roster"]["version"], "start": "12:00", "end": "16:00"}))
    flow.act_as(ben)
    await ok(await flow.post(f"{mine_url(event)}/wuensche/{request_id}/antwort", json={"accept": True}))
    flow.act_as(lead)
    view = await ok(await flow.get(base(event)))
    await ok(await flow.post(f"{base(event)}/requests/{request_id}/approve", json={"version": view["roster"]["version"], "apply": True}))
    told = next(row for row in await notes(flow, ben) if row["title"].endswith("Tausch bestätigt"))
    assert "Du übernimmst" in told["body"] and "12:00–16:00 · Einlass" in told["body"] and "16:00–20:00 · Bar" in told["body"]


# ---------------------------------------------------------------- Review: erledigt, weil sich der Plan geändert hat

@pytest.mark.asyncio
async def test_wunsch_erledigt_durch_anderen_tausch_meldet_sich_und_steht_sichtbar_da(flow):
    lead = await person(flow, "Lena Leitung", areas=["tournaments"])
    anna, ben, carla = await person(flow, "Anna Helferin"), await person(flow, "Ben Theke"), await person(flow, "Carla Kassa")
    event = await make_event(flow)
    flow.act_as(lead)
    view = await ok(await flow.post(f"{base(event)}/areas", json={"version": 0, "name": "Einlass"}))
    view = await shift(flow, event, view, anna, "Einlass", "08:00", "10:00")
    view = await shift(flow, event, view, ben, "Einlass", "16:00", "20:00")
    view = await shift(flow, event, view, carla, "Einlass", "10:00", "12:00")
    view = await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    flow.act_as(carla)
    carla_request = (await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, carla)["id"], "kind": "swap",
                                                                                     "swap_shift_id": block_of(view, ben)["id"]})))["requests"][0]["id"]
    request_id = await swap_accepted(flow, event, view, anna, ben)
    flow.act_as(lead)
    view = await ok(await flow.get(base(event)))
    view = await ok(await flow.post(f"{base(event)}/requests/{request_id}/approve", json={"version": view["roster"]["version"], "apply": True}))
    await ok(await flow.post(f"{base(event)}/publish", json={"version": view["roster"]["version"]}))
    told = [row["title"] for row in await notes(flow, carla)]
    assert told == ["Sommerfest: Dein Wunsch hat sich erledigt, weil sich der Plan geändert hat"]
    flow.act_as(carla)
    mine = await ok(await flow.get(mine_url(event)))
    row = next(row for row in mine["requests"] if row["id"] == carla_request)
    assert (row["status"], row["open"], row["status_label"]) == ("obsolete", False, "Erledigt – der Plan hat sich geändert")


@pytest.mark.asyncio
async def test_wunsch_erledigt_durch_kontoloeschung_der_anderen_person_meldet_sich(flow):
    _lead, anna, ben, event, view = await setup(flow)
    flow.act_as(anna)
    await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, anna)["id"], "kind": "swap",
                                                                   "swap_shift_id": block_of(view, ben)["id"]}))
    flow.act_as(ben)
    assert (await flow.post("/api/dsgvo/anonymize-me")).status_code == 200
    assert [row["title"] for row in await notes(flow, anna)] == ["Sommerfest: Dein Wunsch hat sich erledigt, weil sich der Plan geändert hat"]


# ---------------------------------------------------------------- Entschieden (a): die veröffentlichende Leitung erfährt neue Wünsche

async def lead_notes(flow, lead: dict) -> list[dict]:
    return await flow.db.notifications.find({"user_id": lead["id"], "kind": "duty_request"}, {"_id": 0}).to_list(20)


@pytest.mark.asyncio
async def test_neuer_wunsch_meldet_sich_bei_der_leitung_die_veroeffentlicht_hat_einmal_und_erst_bei_ihr(flow):
    lead, anna, ben, event, view = await setup(flow)
    flow.act_as(anna)
    await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, anna)["id"], "kind": "other", "reason": "Frage"}))
    [note] = await lead_notes(flow, lead)
    assert note["title"] == "Sommerfest: Neuer Änderungswunsch"
    assert note["body"].startswith("Anna Helferin · Sonstiges · ") and "Frage" not in note["body"], "der Grund steht nur am Plan"
    assert note["url"] == f"/admin/events/{event['id']}/dienstplan?tab=wuensche"
    # Tausch: erst nach der Zusage kommt er bei der Leitung an.
    flow.act_as(ben)
    swap = await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, ben)["id"], "kind": "swap",
                                                                          "swap_shift_id": block_of(view, anna)["id"]}))
    assert len(await lead_notes(flow, lead)) == 1
    flow.act_as(anna)
    await ok(await flow.post(f"{mine_url(event)}/wuensche/{swap['requests'][0]['id']}/antwort", json={"accept": True}))
    assert sorted(row["body"].split(" · ")[1] for row in await lead_notes(flow, lead)) == ["Sonstiges", "Tausch"]


@pytest.mark.asyncio
async def test_nach_selbst_aendern_derselbe_satz_wie_beim_eintragen(flow):
    lead, anna, _ben, event, view = await setup(flow)
    flow.act_as(anna)
    mine = await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, anna)["id"], "kind": "cannot", "reason": "Krank"}))
    flow.act_as(lead)
    await ok(await flow.post(f"{base(event)}/requests/{mine['requests'][0]['id']}/approve", json={}))
    [told] = await notes(flow, anna)
    assert "Die Änderung kommt mit dem nächsten veröffentlichten Stand des Dienstplans." in told["body"]
    assert "Die Leitung trägt" not in told["body"]


@pytest.mark.asyncio
async def test_keine_glocke_an_die_leitung_wenn_sie_selbst_das_tausch_ziel_ist(flow):
    lead = await person(flow, "Lena Leitung", areas=["tournaments"])
    ben = await person(flow, "Ben Theke")
    event = await make_event(flow)
    view = await published_plan(flow, event, lead, lead, ben)
    flow.act_as(ben)
    swap = await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, ben)["id"], "kind": "swap",
                                                                          "swap_shift_id": block_of(view, lead)["id"]}))
    flow.act_as(lead)
    await ok(await flow.post(f"{mine_url(event)}/wuensche/{swap['requests'][0]['id']}/antwort", json={"accept": True}))
    assert [row["title"] for row in await lead_notes(flow, lead)] == ["Sommerfest: Ben Theke fragt nach einem Tausch"], \
        "die Leitung hat selbst zugesagt - kein „Neuer Änderungswunsch“ an sie"


@pytest.mark.asyncio
async def test_ohne_recht_oder_zwei_faktor_bekommt_die_leitung_nichts(flow):
    lead, anna, _ben, event, view = await setup(flow)
    await flow.db.users.update_one({"id": lead["id"]}, {"$set": {"mfa_enabled": False}})
    flow.act_as(anna)
    await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, anna)["id"], "kind": "other", "reason": "x"}))
    assert await lead_notes(flow, lead) == []


# ---------------------------------------------------------------- Review: die Antwort in der Glocke folgt der Frist

@pytest.mark.asyncio
async def test_frist_nimmt_die_antwort_auch_aus_der_glocke(flow):
    lead, anna, _ben, event, view = await setup(flow)
    flow.act_as(anna)
    mine = await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, anna)["id"], "kind": "cannot", "reason": "Arzttermin"}))
    flow.act_as(lead)
    await ok(await flow.post(f"{base(event)}/requests/{mine['requests'][0]['id']}/reject", json={"answer": "Wegen deiner Diagnose leider nein"}))
    [before] = await notes(flow, anna)
    assert "Diagnose" in before["body"]
    await duty_requests.purge_reasons(flow.db)
    assert "Diagnose" in (await notes(flow, anna))[0]["body"], "vor der Frist bleibt sie"
    await flow.db.duty_requests.update_many({}, {"$set": {"block.end_at": (now_utc() - timedelta(days=40)).isoformat()}})
    await duty_requests.purge_reasons(flow.db)
    [after] = await notes(flow, anna)
    assert "Diagnose" not in after["body"] and "Antwort der Leitung" not in after["body"]
    assert after["body"].startswith("Kann nicht · ") and after["title"] == before["title"]


# ---------------------------------------------------------------- Review: abgesagtes Event

@pytest.mark.asyncio
async def test_absage_schliesst_offene_wuensche_und_sperrt_zusage_und_bestaetigen(flow):
    lead, anna, ben, event, view = await setup(flow)
    flow.act_as(anna)
    swap_id = (await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, anna)["id"], "kind": "swap",
                                                                              "swap_shift_id": block_of(view, ben)["id"]})))["requests"][0]["id"]
    flow.act_as(ben)
    other_id = (await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, ben)["id"], "kind": "other", "reason": "x"})))["requests"][0]["id"]
    flow.act_as(lead)
    assert (await flow.patch(f"/api/events/{event['id']}", json={"status": "cancelled"})).status_code == 200
    rows = {row["id"]: row for row in await flow.db.duty_requests.find({}, {"_id": 0}).to_list(10)}
    assert {rows[swap_id]["status"], rows[other_id]["status"]} == {"obsolete"} and "open" not in rows[swap_id]
    # Auch ein Wunsch, der (etwa über einen alten Stand) noch offen ist, lässt sich weder zusagen noch bestätigen.
    await flow.db.duty_requests.update_one({"id": swap_id}, {"$set": {"status": "partner", "open": True}})
    await flow.db.duty_requests.update_one({"id": other_id}, {"$set": {"status": "open", "open": True}})
    flow.act_as(ben)
    refused = await flow.post(f"{mine_url(event)}/wuensche/{swap_id}/antwort", json={"accept": True})
    assert refused.status_code == 409 and "abgesagt" in refused.json()["detail"]
    flow.act_as(lead)
    refused = await flow.post(f"{base(event)}/requests/{other_id}/approve", json={})
    assert refused.status_code == 409 and "abgesagt" in refused.json()["detail"]
    # Absage zurückgenommen: nichts öffnet sich von selbst wieder.
    await flow.db.duty_requests.update_many({}, {"$set": {"status": "obsolete"}, "$unset": {"open": ""}})
    assert (await flow.patch(f"/api/events/{event['id']}", json={"status": "scheduled"})).status_code == 200
    assert await flow.db.duty_requests.count_documents({"open": True}) == 0


@pytest.mark.asyncio
async def test_zusage_nach_absage_meldet_das_event_ist_abgesagt(flow):
    """Die Absage hat den Tausch erledigt - eine Antwort darauf (etwa aus einer offenen Seite) nennt den Grund."""
    lead, anna, ben, event, view = await setup(flow)
    flow.act_as(anna)
    swap_id = (await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, anna)["id"], "kind": "swap",
                                                                              "swap_shift_id": block_of(view, ben)["id"]})))["requests"][0]["id"]
    flow.act_as(lead)
    assert (await flow.patch(f"/api/events/{event['id']}", json={"status": "cancelled"})).status_code == 200
    assert (await flow.db.duty_requests.find_one({"id": swap_id}))["status"] == "obsolete"
    flow.act_as(ben)
    for accept in (True, False):
        refused = await flow.post(f"{mine_url(event)}/wuensche/{swap_id}/antwort", json={"accept": accept})
        assert refused.status_code == 409
        assert refused.json()["detail"].startswith("Das Event ist abgesagt.")
    assert (await flow.db.duty_requests.find_one({"id": swap_id}))["status"] == "obsolete"


# ---------------------------------------------------------------- Review: Pausen gehen bei „andere Zeit“ mit

async def time_wish(flow, event, view, anna, start: str, end: str) -> str:
    flow.act_as(anna)
    mine = await ok(await flow.post(f"{mine_url(event)}/wuensche", json={"shift_id": block_of(view, anna)["id"], "kind": "time", "start": start, "end": end}))
    return mine["requests"][0]["id"]


@pytest.mark.asyncio
async def test_andere_zeit_verschiebt_die_pause_um_denselben_versatz(flow):
    lead, anna, _ben, event, view = await setup(flow)
    request_id = await time_wish(flow, event, view, anna, "17:00", "21:00")
    flow.act_as(lead)
    view = await ok(await flow.get(base(event)))
    view = await ok(await flow.post(f"{base(event)}/requests/{request_id}/approve", json={"version": view["roster"]["version"], "apply": True}))
    duty, pause = block_of(view, anna), block_of(view, anna, "break")
    assert (duty["start"], duty["end"], pause["start"], pause["end"]) == ("17:00", "21:00", "19:00", "19:30")
    assert view["decided"] == {"applied": True, "dropped": []}
    assert not [hint for hint in view["hints"] if hint.get("user_id") == anna["id"]]


@pytest.mark.asyncio
async def test_pause_die_nicht_mehr_hineinpasst_faellt_weg_und_die_leitung_erfaehrt_es(flow):
    lead, anna, _ben, event, view = await setup(flow)
    request_id = await time_wish(flow, event, view, anna, "12:00", "14:10")
    flow.act_as(lead)
    view = await ok(await flow.get(base(event)))
    view = await ok(await flow.post(f"{base(event)}/requests/{request_id}/approve", json={"version": view["roster"]["version"], "apply": True}))
    assert [row for row in view["shifts"] if row["kind"] == "break"] == []
    assert len(view["decided"]["dropped"]) == 1 and view["decided"]["dropped"][0].endswith("14:00–14:30 · Pause")
    assert [row["text"] for row in view["removed"]] == view["decided"]["dropped"], "veröffentlicht: entfällt mit dem nächsten Veröffentlichen"
