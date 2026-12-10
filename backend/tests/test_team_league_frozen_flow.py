"""Team-Liga ausbauen, Teil 3 (#2025): Saisons alter Team-Ligen sind eingefroren, und die Terminliste liest einen
Zeitraum weiter als seinen ersten Tag.

- Blätter, Termine und Original-Bilder einer Saison, deren Spur noch eine Team-Liga ist oder die umgewandelt wurde,
  ändert niemand mehr (409, mit ``moved_to`` zur Referenz) - Spiele und Tabelle gingen sonst still verloren.
- Stammdaten der Saison bleiben änderbar; der Endstand bleibt dabei stehen.
- Eine Spur, die schon früher zu einer anderen Art wurde, rechnet und schreibt normal weiter.
Nur erfundene Namen."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import migrations, reference_series  # noqa: E402
from services.reference_calendar import parse_round_lines, round_status  # noqa: E402

ADMIN = "/api/reference-series/admin"
TABLE = [{"team": "Probe Löwen", "rank": 1, "points": 6}, {"team": "Fremd Füchse", "rank": 2, "points": 3}]
MATCHES = [{"home": "Probe Löwen", "away": "Fremd Füchse", "home_score": 2, "away_score": 0, "maps": [],
            "lineup": ["tl-alpha"]}]


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def _old_league(flow, *, kind="team_league", converted=None):
    """Eine alte Team-Liga-Saison, wie sie in der Datenbank liegt: Termin, Blatt mit Spiel, Teilnehmer, Tabelle."""
    await migrations.migrate_points_scheme_templates(flow.db)
    flow.act_as(await flow.add_user(role="club_admin", name="vorstand"))
    await flow.db.reference_lineages.insert_one({
        "id": "alte-liga", "title": "Probe Liga 4vs4", "slug": "probe-liga", "kind": kind, "visibility": "public",
        "is_archived": bool(converted), "partner_ids": []})
    await flow.db.reference_series.insert_one({
        "id": "alte-saison", "lineage_id": "alte-liga", "season": "Season 3", "season_slug": "season-3",
        "status": "completed", "visibility": "public", "rules": {}, "own_teams": [{"name": "Probe Löwen", "aliases": []}],
        **({"converted_reference_id": converted, "reference_id": converted} if converted else {})})
    await flow.db.reference_rounds.insert_one({
        "id": "st1", "series_id": "alte-saison", "order": 1, "code": "ST1", "club_day": "2026-05-13",
        "status": "scored", "kind": "regular", "counts": True, "archived_at": None})
    await flow.db.reference_participants.insert_one({
        "id": "tl-alpha", "series_id": "alte-saison", "name": "Alpha", "link": "external", "is_club_member": False})
    await flow.db.reference_round_results.insert_one({
        "id": "blatt-st1", "series_id": "alte-saison", "round_id": "st1", "status": "published", "version": 1,
        "rows": [], "matches": MATCHES, "official_table": TABLE})
    await flow.db.reference_standings.insert_one({
        "id": "stand-st1", "series_id": "alte-saison", "round_id": "st1", "round_seq": 1, "scope": "table",
        "rows": TABLE})


async def _unchanged(flow):
    sheet = await flow.db.reference_round_results.find_one({"id": "blatt-st1"}, {"_id": 0})
    assert sheet["matches"] == MATCHES and sheet["official_table"] == TABLE and sheet["version"] == 1
    assert (await flow.db.reference_standings.find_one({"id": "stand-st1"}))["rows"] == TABLE
    assert await flow.db.reference_rounds.count_documents({"series_id": "alte-saison"}) == 1
    assert await flow.db.reference_participants.count_documents({"series_id": "alte-saison"}) == 1


@pytest.mark.asyncio
async def test_sheets_rounds_and_originals_of_an_old_team_league_are_frozen(flow):
    await _old_league(flow)
    results = f"{ADMIN}/series/alte-saison/rounds/st1/results"
    saved = await flow.put(results, json={"rows": [{"name": "Alpha", "place": 1}], "status": "published",
                                          "expected_version": 1})
    assert saved.status_code == 409, saved.text
    assert saved.json()["detail"]["message"] == reference_series.FROZEN
    assert (await flow.post(f"{results}/approve", json={"expected_version": 1})).status_code == 409
    assert (await flow.post(f"{results}/discard", json={"expected_version": 1})).status_code == 409
    created = await flow.post(f"{ADMIN}/series/alte-saison/rounds", json={"code": "ST2", "day": "2026-05-20"})
    assert created.status_code == 409, created.text
    original = await flow.post(f"{ADMIN}/series/alte-saison/rounds/st1/originals", content=b"x",
                               headers={"Content-Type": "image/png"})
    assert original.status_code == 409, original.text
    await _unchanged(flow)


@pytest.mark.asyncio
async def test_the_master_data_stays_editable_and_the_end_standing_stays(flow):
    await _old_league(flow)
    renamed = await flow.patch(f"{ADMIN}/series/alte-saison", json={"title": "Probe Liga Saison 3"})
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["title"] == "Probe Liga Saison 3"
    await _unchanged(flow)


@pytest.mark.asyncio
async def test_a_converted_season_names_its_reference(flow):
    await _old_league(flow, converted="ref-alt")
    saved = await flow.put(f"{ADMIN}/series/alte-saison/rounds/st1/results",
                           json={"rows": [], "status": "draft", "expected_version": 1})
    assert saved.status_code == 409
    assert saved.json()["detail"]["moved_to"] == "ref-alt"


@pytest.mark.asyncio
async def test_a_lineage_that_became_another_kind_long_ago_is_not_frozen(flow):
    await _old_league(flow, kind="racing")
    series = await flow.db.reference_series.find_one({"id": "alte-saison"}, {"_id": 0})
    assert await reference_series.is_frozen_team_league(flow.db, series) is False
    created = await flow.post(f"{ADMIN}/series/alte-saison/rounds", json={"code": "R2", "day": "2026-05-20"})
    assert created.status_code == 200, created.text


@pytest.mark.parametrize(("kind", "line", "day", "venue"), [
    ("racing", "R2 · 13.–15.06. 20:00 · Spa", "2026-06-13", "Spa"),
    ("racing", "R1 · 13.06.–15.06.2026 · Monza", "2026-06-13", "Monza"),
    ("series", "T1 · 13.–15.06.", "2026-06-13", None),
])
def test_a_range_in_the_pasted_list_becomes_its_first_day(kind, line, day, venue):
    parsed = parse_round_lines(line, season="2026", today="2026-05-01", default_weekday=None, default_time=None,
                               kind=kind)
    assert parsed["errors"] == []
    [row] = parsed["rows"]
    assert (row["day"], row["venue"]) == (day, venue)


def test_a_stored_range_of_an_old_round_still_counts_as_today():
    old = {"club_day": "2026-11-07", "club_day_end": "2026-11-11", "status": "planned"}
    assert round_status(old, False, "2026-11-09") == "today"
    assert round_status(old, False, "2026-11-12") == "missing"
