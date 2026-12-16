"""Eintritt bei Events anderer Veranstalter (#1689): frei, kostenpflichtig oder noch nicht bekannt, mit Preis als Text,
Ticket-Link nur https und Hinweis. Altdaten ohne Angabe heißen bei fremden Events „noch nicht bekannt“, eigene Events
behalten ihre Abrechnung - ohne dieses Feld in der Antwort."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from models import new_id  # noqa: E402
from routes import seo_render_routes  # noqa: E402
from services import event_entry  # noqa: E402

BASE = {"site_name": "THE LION SQUAD - eSPORTS", "image": "https://example.org/og.png"}


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def _event_ld(flow, slug) -> dict:
    meta = await seo_render_routes.event_meta(flow.db, slug, BASE, "https://example.org")
    graph = meta["json_ld"].get("@graph") or [meta["json_ld"]]
    return next(node for node in graph if node.get("@type") == "Event")


async def _public(flow, slug):
    flow.act_as(None)
    response = await flow.get(f"/api/events/{slug}")
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.asyncio
async def test_external_entry_is_saved_checked_and_shown(flow):
    admin = await flow.add_user(role="tournament_admin", name="leitung")
    flow.act_as(admin)
    created = await flow.post("/api/events", json={
        "name": "Messe Gaming", "status": "scheduled", "owned_by_club": False, "organizer_name": "Messe GmbH",
        "external_entry": {"mode": "paid", "price": "  ab 12 €  ", "ticket_url": "https://tickets.example.org/messe", "note": "Kinder bis 6 frei"},
    })
    assert created.status_code == 200, created.text
    event = created.json()
    assert event["external_entry"] == {"mode": "paid", "price": "ab 12 €", "ticket_url": "https://tickets.example.org/messe", "note": "Kinder bis 6 frei"}

    for bad in ("http://tickets.example.org", "javascript:alert(1)", "https://", "tickets.example.org", "https://ex ample.org"):
        flow.act_as(admin)
        refused = await flow.patch(f"/api/events/{event['id']}", json={"external_entry": {"mode": "paid", "ticket_url": bad}})
        assert refused.status_code == 400, bad
        assert "https" in refused.json()["detail"]
    flow.act_as(admin)
    too_long = await flow.patch(f"/api/events/{event['id']}", json={"external_entry": {"mode": "paid", "price": "x" * 81}})
    assert too_long.status_code == 400

    shown = await _public(flow, event["slug"])
    assert shown["external_entry"]["mode"] == "paid" and shown["external_entry"]["price"] == "ab 12 €"

    flow.act_as(admin)
    listed = await flow.get("/api/events?compact=true")
    card = next(row for row in listed.json() if row["id"] == event["id"])
    assert card["external_entry"]["price"] == "ab 12 €", "Schild an der Event-Karte"

    assert (await _event_ld(flow, event["slug"]))["offers"] == {"@type": "Offer", "url": "https://tickets.example.org/messe", "priceCurrency": "EUR", "price": "12"}

    # „Noch nicht bekannt“: Preis und Link fallen weg, kein Angebot für Google.
    flow.act_as(admin)
    unknown = await flow.patch(f"/api/events/{event['id']}", json={"external_entry": {"mode": "unknown", "price": "15 €", "ticket_url": "https://x.example.org"}})
    assert unknown.status_code == 200, unknown.text
    stored = await flow.db.events.find_one({"id": event["id"]}, {"_id": 0})
    assert stored["external_entry"] == {"mode": "unknown", "price": None, "ticket_url": None, "note": None}
    assert "offers" not in await _event_ld(flow, event["slug"])

    # Leeren: null heißt wieder „noch nicht bekannt“.
    flow.act_as(admin)
    cleared = await flow.patch(f"/api/events/{event['id']}", json={"external_entry": None})
    assert cleared.status_code == 200, cleared.text
    assert (await _public(flow, event["slug"]))["external_entry"]["mode"] == "unknown"


@pytest.mark.asyncio
async def test_old_external_events_are_unknown_and_club_events_keep_billing(flow):
    old_id, club_id = new_id(), new_id()
    await flow.db.events.insert_many([
        {"id": old_id, "slug": "alte-messe", "name": "Alte Messe", "status": "scheduled", "visibility": "public", "owned_by_club": False},
        {"id": club_id, "slug": "vereins-lan", "name": "Vereins-LAN", "status": "scheduled", "visibility": "public", "owned_by_club": True,
         "external_entry": {"mode": "paid", "price": "5 €", "ticket_url": "https://x.example.org", "note": None}},
    ])
    old = await _public(flow, "alte-messe")
    assert old["external_entry"] == {"mode": "unknown", "price": None, "ticket_url": None, "note": None}, "nie „frei“ aus Altdaten"
    club = await _public(flow, "vereins-lan")
    assert "external_entry" not in club, "eigene Events zeigen die Abrechnung, nicht den Veranstalter-Eintritt"
    assert "offers" not in await _event_ld(flow, "vereins-lan")


def test_free_entry_offer_and_price_without_number():
    free = {"owned_by_club": False, "external_entry": {"mode": "free"}}
    assert event_entry.json_ld_offer(free, "https://example.org/events/a") == {"@type": "Offer", "url": "https://example.org/events/a", "priceCurrency": "EUR", "price": "0"}
    vague = {"owned_by_club": False, "external_entry": {"mode": "paid", "price": "Tageskarte an der Kassa"}}
    assert "price" not in event_entry.json_ld_offer(vague, "https://example.org/events/b"), "keine erfundene Zahl"
    assert event_entry.normalize({"mode": "paid", "price": "Tageskarte 15,50 €"})["price"] == "Tageskarte 15,50 €"
    decimal = {"owned_by_club": False, "external_entry": {"mode": "paid", "price": "Tageskarte 15,50 €"}}
    assert event_entry.json_ld_offer(decimal, "https://example.org")["price"] == "15.50"
    with pytest.raises(event_entry.EntryError):
        event_entry.normalize({"mode": "teuer"})
