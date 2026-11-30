"""Unter-Events (#2663): ein vereinsinternes Event hängt an einem öffentlichen - etwa die LAN der Aussteller nach der Messe.

Geprüft über die echten Routen: Wer sieht im Kasten „Dazu gehört“ was (anonym, Community, Mitglied, Speziallink des
Unter-Events, Turnierleitung, Verwaltung), dass Entwürfe und Abgesagte nie darin stehen, dass über das Haupt-Event nichts
vom Unter-Event herauskommt (Liste, Suche, Link-Vorschau, Sitemap, ICS, Abo) und wie der Server das Feld prüft und beim
Löschen oder Archivieren des Haupt-Events löst. Alle Namen sind erfunden.
"""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402
from services.access_links import hash_access_token, new_access_token  # noqa: E402

# Unverwechselbare Namen: Kommt eines dieser Wörter in einer Antwort vor, ist etwas durchgesickert.
LAN = "Ausstellerabend Zetakorn"
INTERN = "Vorstandsrunde Quibbel"
DRAFT = "Entwurfsrunde Wolpertix"
CANCELLED = "Abgesagt Fennoweg"
SECRET_WORDS = ("Zetakorn", "zetakorn", "Quibbel", "quibbel", "Wolpertix", "wolpertix", "Fennoweg", "fennoweg", "Hallenkeller")


@pytest_asyncio.fixture
async def flow(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def event(flow, slug: str, name: str, *, visibility: str = "public", status: str = "scheduled",
                parent: str | None = None, start: str = "2030-04-10T09:00:00+00:00", location: str = "Messehalle") -> dict:
    doc = {
        "id": new_id(), "slug": slug, "name": name, "status": status, "visibility": visibility, "event_type": "general",
        "start_date": start, "end_date": start, "location": location, "description": f"Beschreibung {name}",
    }
    if parent:
        doc["parent_event_id"] = parent
    await flow.db.events.insert_one(dict(doc))
    return doc


async def access_link(flow, target_id: str) -> str:
    token = new_access_token()
    await flow.db.access_links.insert_one({
        "id": new_id(), "target_type": "event", "target_id": target_id, "grants": ["view"],
        "token_hash": hash_access_token(token), "expires_at": None, "max_uses": None, "use_count": 0,
        "user_id": None, "email": None, "note": None, "is_active": True,
    })
    return token


async def fair(flow) -> dict:
    """Die öffentliche Messe mit vier Unter-Events: Mitglieder-LAN, interne Runde, Entwurf, abgesagt."""
    messe = await event(flow, "fruehjahrsmesse-2030", "Frühjahrsmesse 2030")
    lan = await event(flow, "lan-zetakorn", LAN, visibility="members", parent=messe["id"],
                      start="2030-04-12T18:00:00+00:00", location="Hallenkeller")
    intern = await event(flow, "runde-quibbel", INTERN, visibility="internal", parent=messe["id"])
    draft = await event(flow, "runde-wolpertix", DRAFT, visibility="members", status="draft", parent=messe["id"])
    cancelled = await event(flow, "runde-fennoweg", CANCELLED, visibility="members", status="cancelled", parent=messe["id"])
    return {"messe": messe, "lan": lan, "intern": intern, "draft": draft, "cancelled": cancelled}


async def page(flow, slug: str, **params) -> dict:
    res = await flow.get(f"/api/events/{slug}", params=params)
    assert res.status_code == 200, res.text
    return res.json()


def box_names(data: dict) -> set[str]:
    return {row["name"] for row in data.get("sub_events") or []}


def assert_no_secret(text: str, where: str) -> None:
    for word in SECRET_WORDS:
        assert word not in text, f"{where} verrät „{word}“"


def assert_no_secret_word(text: str, word: str, where: str) -> None:
    assert word not in text and word.lower() not in text, f"{where} verrät „{word}“"


async def lead(flow, name: str = "leitung") -> dict:
    """Turnierleitung: Bereich Turniere, nicht Verein - sieht Mitglieder-Events, aber nichts „Nur intern“."""
    return await flow.add_user(role="tournament_admin", name=name)


async def member(flow, name: str = "mitglied") -> dict:
    user = await flow.add_user(name=name)
    user["is_club_member"] = True
    return user


# --------------------------------------------------------------------------- Sichtbarkeit im Kasten
@pytest.mark.asyncio
async def test_strangers_see_no_box_and_no_trace(flow):
    rows = await fair(flow)
    flow.act_as(None)
    res = await flow.get(f"/api/events/{rows['messe']['slug']}")
    assert res.status_code == 200
    assert "sub_events" not in res.json()
    assert_no_secret(res.text, "Die Messe-Seite anonym")

    flow.act_as(await flow.add_user(name="community"))
    res = await flow.get(f"/api/events/{rows['messe']['slug']}")
    assert "sub_events" not in res.json(), "Community ohne Mitgliedschaft sieht keinen Kasten"
    assert_no_secret(res.text, "Die Messe-Seite für die Community")


@pytest.mark.asyncio
async def test_member_sees_only_the_member_event(flow):
    rows = await fair(flow)
    flow.act_as(await member(flow))
    data = await page(flow, rows["messe"]["slug"])
    assert box_names(data) == {LAN}, "kein Internes, kein Entwurf, nichts Abgesagtes"
    item = data["sub_events"][0]
    assert item["slug"] == "lan-zetakorn"
    assert item["visibility"] == "members"
    assert item["location"] == "Hallenkeller"
    assert item["start_date"] == "2030-04-12T18:00:00+00:00"
    assert "description" not in item and "parent_event_id" not in item


@pytest.mark.asyncio
async def test_special_link_of_the_sub_event_opens_only_that_one(flow):
    rows = await fair(flow)
    token = await access_link(flow, rows["lan"]["id"])
    flow.act_as(None)
    data = await page(flow, rows["messe"]["slug"], access=token)
    assert box_names(data) == {LAN}
    assert data["sub_events"][0]["access_link"]["target_id"] == rows["lan"]["id"]
    # Der Link des Unter-Events öffnet nicht die interne Runde daneben.
    assert INTERN not in box_names(data)
    # Ein Link für den Entwurf zeigt ihn trotzdem nicht im Kasten.
    draft_token = await access_link(flow, rows["draft"]["id"])
    assert "sub_events" not in await page(flow, rows["messe"]["slug"], access=draft_token)
    # Ein fremdes Token ändert nichts.
    assert "sub_events" not in await page(flow, rows["messe"]["slug"], access="kein-gueltiges-token")


@pytest.mark.asyncio
async def test_tournament_lead_and_admin(flow):
    rows = await fair(flow)
    flow.act_as(await lead(flow))
    assert box_names(await page(flow, rows["messe"]["slug"])) == {LAN}, "Leitung sieht Mitglieder-Events, nicht Internes"
    # Auch die Verwaltung zeigt der Leitung (Bereich Turniere, nicht Verein) das interne Unter-Event nicht - nur, dass es
    # eines gibt: Damit bleibt die Wahl „Gehört zu Event“ für das Haupt-Event gesperrt (Review #2663).
    res = await flow.get(f"/api/admin/events/{rows['messe']['id']}")
    assert res.status_code == 200, res.text
    assert {row["name"] for row in res.json()["sub_events"]} == {LAN, DRAFT, CANCELLED}
    assert res.json()["hidden_sub_events"] == 1
    assert_no_secret_word(res.text, "Quibbel", "Die Verwaltungsansicht für die Leitung")
    assert rows["intern"]["id"] not in res.text and rows["intern"]["slug"] not in res.text

    admin = await flow.add_staff()
    flow.act_as(admin)
    assert box_names(await page(flow, rows["messe"]["slug"])) == {LAN, INTERN}, "Entwurf und Abgesagtes nie im Kasten"
    # In der Verwaltung stehen alle - auch Entwurf und Abgesagtes.
    res = await flow.get(f"/api/admin/events/{rows['messe']['id']}")
    assert res.status_code == 200, res.text
    assert {row["name"] for row in res.json()["sub_events"]} == {LAN, INTERN, DRAFT, CANCELLED}
    assert res.json()["hidden_sub_events"] == 0
    assert res.json()["parent_event"] is None
    child = (await flow.get(f"/api/admin/events/{rows['lan']['id']}")).json()
    assert child["parent_event"]["id"] == rows["messe"]["id"]
    assert child["sub_events"] == []


@pytest.mark.asyncio
async def test_event_without_sub_events_answers_as_before(flow):
    plain = await event(flow, "sommerfest", "Sommerfest")
    flow.act_as(await member(flow))
    data = await page(flow, plain["slug"])
    assert "sub_events" not in data and "parent_event" not in data and "parent_event_id" not in data


# --------------------------------------------------------------------------- Rückverweis
@pytest.mark.asyncio
async def test_sub_event_points_back_to_a_visible_parent(flow):
    rows = await fair(flow)
    flow.act_as(await member(flow))
    data = await page(flow, rows["lan"]["slug"])
    assert data["parent_event"] == {"id": rows["messe"]["id"], "slug": rows["messe"]["slug"], "name": "Frühjahrsmesse 2030"}
    assert "parent_event_id" not in data

    # Speziallink ohne Konto: Die LAN öffnet sich, die öffentliche Messe steht als „Teil von“ da.
    token = await access_link(flow, rows["lan"]["id"])
    flow.act_as(None)
    assert (await page(flow, rows["lan"]["slug"], access=token))["parent_event"]["slug"] == rows["messe"]["slug"]


@pytest.mark.asyncio
async def test_public_sub_event_never_reveals_a_hidden_parent(flow):
    hidden = await event(flow, "runde-quibbel-haupt", INTERN, visibility="internal")
    child = await event(flow, "offener-abend", "Offener Abend", parent=hidden["id"])
    flow.act_as(None)
    res = await flow.get(f"/api/events/{child['slug']}")
    assert res.status_code == 200
    assert "parent_event" not in res.json() and "parent_event_id" not in res.json()
    assert hidden["id"] not in res.text
    listing = await flow.get("/api/events")
    assert hidden["id"] not in listing.text, "die Liste verrät die Kennung des internen Haupt-Events nicht"


# --------------------------------------------------------------------------- Kein Weg über das Haupt-Event
@pytest.mark.asyncio
async def test_no_channel_of_the_parent_leaks_the_sub_event(flow):
    rows = await fair(flow)
    flow.act_as(None)
    slug = rows["messe"]["slug"]
    checks = {
        "Event-Liste": await flow.get("/api/events"),
        "Event-Liste kompakt": await flow.get("/api/events", params={"compact": True, "upcoming": True}),
        "Suche": await flow.get("/api/search", params={"q": "Zetakorn"}),
        "Suche nach der Messe": await flow.get("/api/search", params={"q": "Frühjahrsmesse"}),
        "Link-Vorschau": await flow.get("/api/seo/meta", params={"path": f"/events/{slug}"}),
        "Sitemap": await flow.get("/sitemap.xml"),
        "ICS der Messe": await flow.get(f"/api/calendar/events/{slug}.ics"),
        "Abo": await flow.get("/api/calendar/feed.ics"),
        "Hinweise": await flow.get(f"/api/events/{slug}/notices"),
    }
    for where, res in checks.items():
        assert res.status_code == 200, f"{where}: {res.status_code} {res.text[:200]}"
        # Die Suche wiederholt die Frage - geprüft werden ihre Treffer.
        text = str(res.json()["items"]) if where.startswith("Suche") else res.text
        assert_no_secret(text, where)
    assert checks["Suche"].json()["items"] == []
    # Die Messe selbst ist überall da, wo sie hingehört.
    assert slug in checks["Event-Liste"].text
    assert slug in checks["Sitemap"].text


# --------------------------------------------------------------------------- Prüfung am Server
async def save(flow, event_id: str, **body):
    return await flow.patch(f"/api/events/{event_id}", json=body)


@pytest.mark.asyncio
async def test_server_refuses_self_missing_chain_and_archived(flow):
    flow.act_as(await flow.add_staff())
    messe = await event(flow, "messe", "Messe")
    lan = await event(flow, "lan", "LAN")
    other = await event(flow, "anderes", "Anderes")

    res = await save(flow, messe["id"], parent_event_id=messe["id"])
    assert res.status_code == 400 and "sich selbst" in res.json()["detail"]
    res = await save(flow, lan["id"], parent_event_id="gibt-es-nicht")
    assert res.status_code == 400 and "gibt es nicht" in res.json()["detail"]

    linked = await save(flow, lan["id"], parent_event_id=messe["id"])
    assert linked.status_code == 200, linked.text
    # Keine Kette: An ein Unter-Event hängt nichts an …
    res = await save(flow, other["id"], parent_event_id=lan["id"])
    assert res.status_code == 400 and "verschachteln" in res.json()["detail"]
    # … und ein Haupt-Event hängt an keinem anderen.
    res = await save(flow, messe["id"], parent_event_id=other["id"])
    assert res.status_code == 400 and "Unter-Events" in res.json()["detail"]

    archived = await event(flow, "alt", "Alt", status="archived")
    res = await save(flow, other["id"], parent_event_id=archived["id"])
    assert res.status_code == 400 and "archiviert" in res.json()["detail"]

    # null löst den Bezug.
    cleared = await save(flow, lan["id"], parent_event_id=None)
    assert cleared.status_code == 200, cleared.text
    assert (await flow.db.events.find_one({"id": lan["id"]}))["parent_event_id"] is None
    stored = await flow.db.events.find_one({"id": other["id"]})
    assert not stored.get("parent_event_id"), "abgelehnt heißt: nichts gespeichert"


@pytest.mark.asyncio
async def test_create_with_parent_and_rights(flow):
    messe = await event(flow, "messe", "Messe")
    flow.act_as(await flow.add_user(name="community"))
    refused = await save(flow, messe["id"], name="Anders")
    assert refused.status_code == 403
    refused = await flow.post("/api/events", json={"name": "LAN", "parent_event_id": messe["id"]})
    assert refused.status_code == 403

    flow.act_as(await flow.add_staff())
    res = await flow.post("/api/events", json={"name": "LAN der Aussteller", "visibility": "members", "parent_event_id": messe["id"]})
    assert res.status_code == 200, res.text
    assert res.json()["parent_event_id"] == messe["id"]
    plain = await flow.post("/api/events", json={"name": "Eigenständig"})
    assert "parent_event_id" not in (await flow.db.events.find_one({"id": plain.json()["id"]}, {"_id": 0})), "kein leeres Feld"
    res = await flow.post("/api/events", json={"name": "Kette", "parent_event_id": res.json()["id"]})
    assert res.status_code == 400


@pytest.mark.asyncio
async def test_deleting_or_archiving_the_parent_keeps_the_sub_events(flow):
    flow.act_as(await flow.add_staff())
    messe = await event(flow, "messe", "Messe", status="draft")
    lan = await event(flow, "lan", "LAN", visibility="members", parent=messe["id"])
    res = await flow.delete(f"/api/events/{messe['id']}")
    assert res.status_code == 200, res.text
    kept = await flow.db.events.find_one({"id": lan["id"]})
    assert kept is not None and kept["parent_event_id"] is None

    herbst = await event(flow, "herbstmesse", "Herbstmesse")
    lan2 = await event(flow, "lan2", "LAN 2", visibility="members", parent=herbst["id"])
    archived = await save(flow, herbst["id"], status="archived")
    assert archived.status_code == 200, archived.text
    assert (await flow.db.events.find_one({"id": lan2["id"]}))["parent_event_id"] is None


# --------------------------------------------------------------------------- Turnierleitung (Review #2663)
@pytest.mark.asyncio
async def test_lead_cannot_probe_or_attach_to_a_hidden_parent(flow):
    """Die Leitung hängt ihr Event nicht an ein Haupt-Event, das sie nicht sehen darf - und erfährt über den Fehlertext
    nicht, ob es die Kennung gibt, ob sie archiviert ist oder selbst an einem Event hängt."""
    mine = await event(flow, "meins", "Meins")
    hidden = await event(flow, "intern-haupt", INTERN, visibility="internal")
    hidden_archived = await event(flow, "intern-alt", "Intern alt", visibility="internal", status="archived")
    top = await event(flow, "intern-oben", "Intern oben", visibility="internal")
    hidden_child = await event(flow, "intern-kind", "Intern Kind", visibility="internal", parent=top["id"])
    flow.act_as(await lead(flow))

    missing = await save(flow, mine["id"], parent_event_id="gibt-es-nicht")
    assert missing.status_code == 400
    for target in (hidden, hidden_archived, hidden_child):
        res = await save(flow, mine["id"], parent_event_id=target["id"])
        assert res.status_code == 400, res.text
        assert res.json()["detail"] == missing.json()["detail"], f"{target['slug']}: anderer Satz als „gibt es nicht“"
    assert not (await flow.db.events.find_one({"id": mine["id"]})).get("parent_event_id")
    # Ein Mitglieder-Event sieht die Leitung - daran darf sie hängen.
    visible = await event(flow, "mitglieder-haupt", "Mitglieder-Haupt", visibility="members")
    ok = await save(flow, mine["id"], parent_event_id=visible["id"])
    assert ok.status_code == 200, ok.text


@pytest.mark.asyncio
async def test_lead_never_sees_the_id_of_a_hidden_parent(flow):
    hidden = await event(flow, "intern-haupt", INTERN, visibility="internal")
    child = await event(flow, "offener-abend", "Offener Abend", parent=hidden["id"])
    flow.act_as(await lead(flow))

    view = await flow.get(f"/api/admin/events/{child['id']}")
    assert view.status_code == 200, view.text
    assert view.json()["parent_event"] is None
    assert view.json()["parent_hidden"] is True and "parent_event_id" not in view.json()
    assert hidden["id"] not in view.text
    # Den verborgenen Bezug löst oder ersetzt die Leitung nicht - anderes speichert sie wie gewohnt.
    refused = await save(flow, child["id"], parent_event_id=None)
    assert refused.status_code == 403, refused.text
    renamed = await save(flow, child["id"], description="Neu beschrieben")
    assert renamed.status_code == 200, renamed.text
    assert hidden["id"] not in renamed.text, "auch die Antwort aufs Speichern verrät die Kennung nicht"
    assert (await flow.db.events.find_one({"id": child["id"]}))["parent_event_id"] == hidden["id"]
    detail = await flow.get(f"/api/events/{child['slug']}")
    assert detail.status_code == 200
    assert "parent_event" not in detail.json() and "parent_event_id" not in detail.json()
    assert hidden["id"] not in detail.text
    managed = await flow.get("/api/events", params={"include_drafts": True})
    assert managed.status_code == 200
    assert child["id"] in managed.text and hidden["id"] not in managed.text, "die Verwaltungsliste verrät die Kennung nicht"
    # Statt der Kennung sagt die Zeile, dass es einen Bezug gibt - sonst böte die Wahl das Unter-Event als Haupt-Event an.
    row = next(item for item in managed.json() if item["id"] == child["id"])
    assert row["parent_hidden"] is True and "parent_event_id" not in row

    # Wer das Haupt-Event sehen darf, bekommt Bezug und Kennung.
    flow.act_as(await flow.add_staff())
    assert (await flow.get(f"/api/admin/events/{child['id']}")).json()["parent_event"]["id"] == hidden["id"]
    managed = await flow.get("/api/events", params={"include_drafts": True})
    row = next(item for item in managed.json() if item["id"] == child["id"])
    assert row["parent_event_id"] == hidden["id"] and "parent_hidden" not in row


@pytest.mark.asyncio
async def test_box_decides_once_per_visibility_and_sorts_by_time(flow, monkeypatch):
    from services import event_parent

    messe = await event(flow, "messe", "Messe")
    for index, start in enumerate(["2030-04-12T18:00:00+00:00", "2030-04-11T18:00:00+00:00", "2030-04-13T18:00:00+00:00"]):
        await event(flow, f"lan-{index}", f"LAN {index}", visibility="members", parent=messe["id"], start=start)
    await event(flow, "runde", "Runde", visibility="internal", parent=messe["id"], start="2030-04-10T18:00:00+00:00")
    calls: list[str] = []
    real = event_parent.lead_can_see

    async def counted(user, visibility):
        calls.append(visibility)
        return await real(user, visibility)

    monkeypatch.setattr(event_parent, "lead_can_see", counted)
    flow.act_as(await member(flow))
    data = await page(flow, "messe")
    assert [row["slug"] for row in data["sub_events"]] == ["lan-1", "lan-0", "lan-2"]
    assert sorted(calls) == ["internal", "members"], "je Sichtbarkeit einmal entscheiden, nicht je Zeile"
