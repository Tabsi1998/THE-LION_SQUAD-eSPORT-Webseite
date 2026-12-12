"""Bildzeit der Sponsoren am TV (#1955, TAB-527): der Takt der TV-Seite zählt Sekunden je Sponsor, Turnier, Event und
Art - nur Summen. Was nicht glaubhaft ist (fremdes oder abgesagtes Turnier, falscher Tag, Sponsor nicht am TV, zu viele
Sekunden), zählt nicht. Erfundene Firmen."""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402
from models import now_utc  # noqa: E402
from services import sponsor_airtime  # noqa: E402

BROWSER = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/140.0 Safari/537.36"}


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def tv_sponsor(flow, name="Probefirma TV", **fields):
    flow.act_as(await flow.add_staff())
    res = await flow.post("/api/sponsors", json={"name": name, "tier": "platinum", "show_on_tv": True, **fields})
    assert res.status_code == 200, res.text
    flow.act_as(None)
    return res.json()


async def add_event(flow, **fields):
    event = {"id": new_id(), "name": "Testevent", "status": "scheduled", "start_date": now_utc().isoformat(), **fields}
    await flow.db.events.insert_one(dict(event))
    return event


async def beat(flow, **body):
    res = await flow.post("/api/sponsors/bildzeit", json=body, headers=BROWSER)
    assert res.status_code == 204, res.text


async def stored(flow, sponsor_id=None):
    query = {"sponsor_id": sponsor_id} if sponsor_id else {}
    return await flow.db.sponsor_airtime_daily.find(query, {"_id": 0}).to_list(100)


@pytest.mark.asyncio
async def test_tournament_beat_adds_seconds_per_kind_and_takes_the_event_from_the_tournament(flow):
    sponsor = await tv_sponsor(flow)
    event = await add_event(flow)
    tournament = await flow.create_tournament(status="live", start_date=now_utc().isoformat(), event_id=event["id"])
    for _ in range(3):
        await beat(flow, tournament_id=tournament["id"], items=[{"sponsor_id": sponsor["id"], "kind": "moment", "seconds": 30}])
    await beat(flow, tournament_id=tournament["id"], items=[{"sponsor_id": sponsor["id"], "kind": "presented", "seconds": 20}])

    rows = await stored(flow, sponsor["id"])
    assert {(row["kind"], row["seconds"]) for row in rows} == {("moment", 90), ("presented", 20)}
    assert all(row["tournament_id"] == tournament["id"] and row["event_id"] == event["id"] for row in rows)
    assert all(set(row) == {"sponsor_id", "day", "tournament_id", "event_id", "kind", "seconds"} for row in rows)

    totals = await sponsor_airtime.totals(flow.db, sponsor["id"])
    assert totals["seconds"] == 110
    assert totals["by_tournament"] == {tournament["id"]: 110}
    assert totals["by_event"] == {event["id"]: 110}


@pytest.mark.asyncio
async def test_event_beat_counts_for_the_event(flow):
    sponsor = await tv_sponsor(flow)
    event = await add_event(flow)
    await beat(flow, event_id=event["id"], items=[{"sponsor_id": sponsor["id"], "kind": "moment", "seconds": 15}])
    assert [(row["tournament_id"], row["event_id"], row["seconds"]) for row in await stored(flow)] == [(None, event["id"], 15)]


@pytest.mark.asyncio
async def test_one_beat_is_capped_at_sixty_seconds(flow):
    sponsor = await tv_sponsor(flow)
    tournament = await flow.create_tournament(status="live", start_date=now_utc().isoformat())
    await beat(flow, tournament_id=tournament["id"], items=[{"sponsor_id": sponsor["id"], "kind": "moment", "seconds": 3600}])
    await beat(flow, tournament_id=tournament["id"], items=[{"sponsor_id": sponsor["id"], "kind": "moment", "seconds": 50},
                                                            {"sponsor_id": sponsor["id"], "kind": "moment", "seconds": 50}])
    assert [row["seconds"] for row in await stored(flow)] == [120]


@pytest.mark.asyncio
async def test_a_day_is_capped(flow):
    sponsor = await tv_sponsor(flow)
    tournament = await flow.create_tournament(status="live", start_date=now_utc().isoformat())
    await beat(flow, tournament_id=tournament["id"], items=[{"sponsor_id": sponsor["id"], "kind": "moment", "seconds": 30}])
    await flow.db.sponsor_airtime_daily.update_many({}, {"$set": {"seconds": sponsor_airtime.DAY_SECONDS_MAX - 10}})
    await beat(flow, tournament_id=tournament["id"], items=[{"sponsor_id": sponsor["id"], "kind": "moment", "seconds": 30}])
    await beat(flow, tournament_id=tournament["id"], items=[{"sponsor_id": sponsor["id"], "kind": "moment", "seconds": 30}])
    assert [row["seconds"] for row in await stored(flow)] == [sponsor_airtime.DAY_SECONDS_MAX]


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["abgesagt", "entwurf", "vor-einer-woche", "unbekannt", "beides", "nichts"])
async def test_implausible_scope_does_not_count(flow, case):
    sponsor = await tv_sponsor(flow)
    today = now_utc()
    tournament = await flow.create_tournament(
        status={"abgesagt": "cancelled", "entwurf": "draft"}.get(case, "live"),
        start_date=(today - timedelta(days=7) if case == "vor-einer-woche" else today).isoformat())
    event = await add_event(flow)
    body = {
        "unbekannt": {"tournament_id": "gibt-es-nicht"},
        "beides": {"tournament_id": tournament["id"], "event_id": event["id"]},
        "nichts": {},
    }.get(case, {"tournament_id": tournament["id"]})
    await beat(flow, **body, items=[{"sponsor_id": sponsor["id"], "kind": "moment", "seconds": 30}])
    assert await stored(flow) == []


@pytest.mark.asyncio
async def test_only_active_tv_sponsors_count(flow):
    on_tv = await tv_sponsor(flow, name="Am TV")
    not_on_tv = await tv_sponsor(flow, name="Nicht am TV", show_on_tv=False)
    tournament = await flow.create_tournament(status="live", start_date=now_utc().isoformat())
    await beat(flow, tournament_id=tournament["id"], items=[
        {"sponsor_id": on_tv["id"], "kind": "moment", "seconds": 30},
        {"sponsor_id": not_on_tv["id"], "kind": "moment", "seconds": 30},
        {"sponsor_id": "gibt-es-nicht", "kind": "moment", "seconds": 30},
    ])
    assert [row["sponsor_id"] for row in await stored(flow)] == [on_tv["id"]]


@pytest.mark.asyncio
async def test_bots_and_bad_bodies_do_not_count(flow):
    sponsor = await tv_sponsor(flow)
    tournament = await flow.create_tournament(status="live", start_date=now_utc().isoformat())
    item = {"sponsor_id": sponsor["id"], "kind": "moment", "seconds": 30}
    res = await flow.post("/api/sponsors/bildzeit", json={"tournament_id": tournament["id"], "items": [item]}, headers={"User-Agent": "Googlebot/2.1"})
    assert res.status_code == 204
    bad = await flow.post("/api/sponsors/bildzeit", json={"tournament_id": tournament["id"], "items": [{**item, "kind": "laufband"}]}, headers=BROWSER)
    assert bad.status_code == 422
    assert await stored(flow) == []


@pytest.mark.asyncio
async def test_deleting_a_sponsor_removes_its_airtime(flow):
    sponsor = await tv_sponsor(flow)
    tournament = await flow.create_tournament(status="live", start_date=now_utc().isoformat())
    await beat(flow, tournament_id=tournament["id"], items=[{"sponsor_id": sponsor["id"], "kind": "moment", "seconds": 30}])
    assert len(await stored(flow)) == 1
    flow.act_as(await flow.add_staff(name="Redaktion"))
    res = await flow.delete(f"/api/sponsors/{sponsor['id']}")
    assert res.status_code == 200, res.text
    assert await stored(flow) == []


@pytest.mark.parametrize("seconds, text", [(0, "0 Min."), (20, "unter 1 Min."), (60, "1 Min."), (12 * 60 + 59, "12 Min."),
                                           (3600, "1 Std."), (2 * 3600 + 15 * 60, "2 Std. 15 Min.")])
def test_duration_text(seconds, text):
    assert sponsor_airtime.duration_text(seconds) == text
