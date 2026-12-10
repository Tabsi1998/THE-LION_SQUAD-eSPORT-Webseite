"""Team-Liga ausbauen, Teil 1 (#2025) über die echten Routen und die Startmigration:

- Keine neue Team-Liga: weder als neue Spur noch als Wechsel der Art noch als neue Saison einer bestehenden Team-Liga.
  Bestehende Team-Ligen bleiben bearbeitbar, Rennliga und Turnierserie legen weiter an.
- Vorher sichern: Migration 26 legt jede Team-Liga-Spur mit allem, was daran hängt, unverändert in
  ``team_league_backups`` ab, ändert keine Quelldaten, protokolliert die Zahlen und zieht bei einem zweiten Lauf nur den
  neuesten Stand nach. Rennliga und Turnierserie bleiben draußen.
Nur erfundene Namen."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import account_erasure, migrations, series_kinds  # noqa: E402
from services.team_league_backup import BACKUP_COLLECTION, SERIES_CHILDREN, backup_team_league  # noqa: E402

ADMIN = "/api/reference-series/admin"


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def _board(flow):
    await migrations.migrate_points_scheme_templates(flow.db)
    admin = await flow.add_user(role="club_admin", name="vorstand")
    flow.act_as(admin)
    return admin


async def _old_league(db, lineage_id="alte-liga", series_id="alte-saison"):
    """Eine Team-Liga von früher, wie sie in der Datenbank liegt - mit Termin, Blatt, Teilnehmer und Saison-Referenz."""
    await db.reference_lineages.insert_one({
        "id": lineage_id, "title": "Probe Liga 4vs4", "slug": lineage_id, "kind": "team_league",
        "visibility": "public", "is_archived": False, "partner_ids": []})
    await db.reference_series.insert_one({
        "id": series_id, "lineage_id": lineage_id, "season": "Season 3", "season_slug": "season-3",
        "status": "completed", "visibility": "public", "rules": {}, "reference_id": f"ref-{series_id}"})
    for name in SERIES_CHILDREN:
        # Eigene Schlüssel je Saison - die eindeutigen Indizes des Betriebs (round_id, Saison-Team) greifen auch hier.
        await db[name].insert_one({"id": f"{name}-{series_id}", "series_id": series_id,
                                   "round_id": f"runde-{name}-{series_id}", "scope": name,
                                   "user_id": f"konto-{name}-{series_id}", "role": "captain"})
    await db.references.insert_one({"id": f"ref-{series_id}", "title": "Probe Liga Season 3", "placement": 2})
    await db.references.insert_one({"id": f"ref-tag-{series_id}", "title": "Probe Liga Spieltag",
                                    "series_id": series_id})
    await db.reference_bundles.insert_one({"id": f"buendel-{series_id}", "lineage_id": lineage_id})
    await db.map_pools.insert_many([
        {"id": f"pool-{series_id}-{version}", "scope": "reference_series", "scope_id": series_id, "version": version}
        for version in (1, 2)])


# ---------------------------------------------------------------- keine neue Team-Liga
@pytest.mark.asyncio
async def test_a_new_team_league_cannot_be_created_but_racing_and_series_can(flow):
    await _board(flow)
    response = await flow.post(f"{ADMIN}/lineages", json={"title": "Probe Liga", "kind": "team_league"})
    assert response.status_code == 422, response.text
    assert response.json()["detail"] == series_kinds.RETIRED_MESSAGE
    assert await flow.db.reference_lineages.count_documents({}) == 0
    for kind in ("racing", "series"):
        response = await flow.post(f"{ADMIN}/lineages", json={"title": f"Probe {kind}", "kind": kind})
        assert response.status_code == 200, response.text


@pytest.mark.asyncio
async def test_no_lineage_turns_into_a_team_league(flow):
    await _board(flow)
    cup = (await flow.post(f"{ADMIN}/lineages", json={"title": "Probe Cup", "kind": "series"})).json()
    response = await flow.patch(f"{ADMIN}/lineages/{cup['id']}", json={"kind": "team_league"})
    assert response.status_code == 422, response.text
    assert (await flow.db.reference_lineages.find_one({"id": cup["id"]}))["kind"] == "series"


@pytest.mark.asyncio
async def test_an_existing_team_league_stays_editable_but_gets_no_new_season(flow):
    await _board(flow)
    await _old_league(flow.db)
    response = await flow.patch(f"{ADMIN}/lineages/alte-liga", json={"kind": "team_league", "label": "4vs4"})
    assert response.status_code == 200, response.text
    assert response.json()["label"] == "4vs4"
    response = await flow.post(f"{ADMIN}/series", json={"lineage_id": "alte-liga", "season": "Season 4"})
    assert response.status_code == 422, response.text
    assert await flow.db.reference_series.count_documents({"lineage_id": "alte-liga"}) == 1


@pytest.mark.asyncio
async def test_the_admin_overview_marks_the_team_league_as_retired(flow):
    await _board(flow)
    response = await flow.get(ADMIN)
    assert response.status_code == 200, response.text
    profiles = response.json()["kind_profiles"]
    assert {kind: profile["retired"] for kind, profile in profiles.items()} == {
        "racing": False, "series": False, "team_league": True}


# ---------------------------------------------------------------- vorher sichern
async def _snapshot(db) -> dict:
    names = ("reference_lineages", "reference_series", "references", "reference_bundles", "map_pools", *SERIES_CHILDREN)
    return {name: await db[name].find({}, {"_id": 0}).sort("id", 1).to_list(None) for name in names}


@pytest.mark.asyncio
async def test_the_migration_backs_up_every_team_league_document_and_changes_nothing(flow):
    db = flow.db
    await _old_league(db)
    # Andere Arten bleiben draußen.
    await db.reference_lineages.insert_one({"id": "rennen", "title": "Probe Rennliga", "kind": "racing"})
    await db.reference_series.insert_one({"id": "rennen-2026", "lineage_id": "rennen", "season": "2026"})
    await db.reference_rounds.insert_one({"id": "rennen-r1", "series_id": "rennen-2026"})
    await db.references.insert_one({"id": "ref-rennen", "title": "Probe Rennen", "series_id": "rennen-2026"})
    await db.map_pools.insert_one({"id": "pool-rennen", "scope": "reference_series", "scope_id": "rennen-2026"})
    await db.map_pools.insert_one({"id": "pool-turnier", "scope": "tournament", "scope_id": "alte-saison"})
    before = await _snapshot(db)

    result = await migrations.migrate_team_league_backup(db)

    assert result == "14 documents from 1 team-league lineages (1 seasons) backed up"
    assert await _snapshot(db) == before
    rows = await db[BACKUP_COLLECTION].find({}, {"_id": 0}).to_list(None)
    stored = {(row["collection"], row["source_id"]): row for row in rows}
    expected = {("reference_lineages", "alte-liga"), ("reference_series", "alte-saison"),
                ("references", "ref-alte-saison"), ("references", "ref-tag-alte-saison"),
                ("reference_bundles", "buendel-alte-saison"), ("map_pools", "pool-alte-saison-1"),
                ("map_pools", "pool-alte-saison-2"),
                *((name, f"{name}-alte-saison") for name in SERIES_CHILDREN)}
    assert set(stored) == expected
    original = next(item for item in before["reference_series"] if item["id"] == "alte-saison")
    assert stored[("reference_series", "alte-saison")]["doc"] == original
    assert {row["lineage_id"] for row in rows} == {"alte-liga"}
    assert stored[("references", "ref-alte-saison")]["series_id"] == "alte-saison"
    log = await db.audit_logs.find_one({"action": "team_league.backup"}, {"_id": 0})
    assert log["data"]["documents"] == 14 and log["data"]["seasons"] == 1
    assert log["data"]["collections"]["references"] == 2


@pytest.mark.asyncio
async def test_a_second_run_never_overwrites_the_first_backup(flow):
    db = flow.db
    await _old_league(db)
    await backup_team_league(db, reason="erster")
    first = await db[BACKUP_COLLECTION].find_one({"source_id": "alte-saison"}, {"_id": 0})
    await db.reference_series.update_one({"id": "alte-saison"}, {"$set": {"status": "archived"}})
    await _old_league(db, lineage_id="zweite-liga", series_id="zweite-saison")

    summary = await backup_team_league(db, reason="zweiter")

    assert summary["lineages"] == 2 and summary["documents"] == 28
    assert await db[BACKUP_COLLECTION].count_documents({}) == 28
    again = await db[BACKUP_COLLECTION].find_one({"source_id": "alte-saison"}, {"_id": 0})
    # QA TAB-310: der erste Stand bleibt - ein späterer Lauf vermerkt nur, dass er das Dokument gesehen hat.
    assert again["doc"] == first["doc"] and again["doc"]["status"] == "completed" and again["reason"] == "erster"
    assert (again["id"], again["first_backed_up_at"]) == (first["id"], first["first_backed_up_at"])
    assert again["last_seen_at"]


@pytest.mark.asyncio
async def test_without_team_leagues_the_backup_is_empty_but_logged(flow):
    await flow.db.reference_lineages.insert_one({"id": "cup", "title": "Probe Cup", "kind": "series"})
    result = await migrations.migrate_team_league_backup(flow.db)
    assert result == "0 documents from 0 team-league lineages (0 seasons) backed up"
    assert await flow.db[BACKUP_COLLECTION].count_documents({}) == 0
    assert await flow.db.audit_logs.count_documents({"action": "team_league.backup"}) == 1


@pytest.mark.asyncio
async def test_account_erasure_reaches_the_backup_like_the_original(flow):
    db = flow.db
    await _old_league(db)
    await db.reference_series_staff.insert_one({"id": "captain", "series_id": "alte-saison", "user_id": "konto-1"})
    await db.reference_participants.insert_many([
        {"id": "eigen", "series_id": "alte-saison", "name": "Probe Alpha", "profile_id": "profil-1", "link": "member",
         "is_club_member": True, "read_aliases": ["Alpha"]},
        {"id": "verein", "series_id": "alte-saison", "name": "Probe Beta", "profile_id": "profil-2", "link": "member",
         "is_club_member": True}])
    await backup_team_league(db, reason="probe")

    await account_erasure.erase_related(db, {"id": "konto-1"}, "2026-12-09T10:00:00+00:00")
    await account_erasure._series_links(db, ["profil-1"], "2026-12-09T10:00:00+00:00")

    assert await db[BACKUP_COLLECTION].count_documents({"source_id": "captain"}) == 0
    own = (await db[BACKUP_COLLECTION].find_one({"source_id": "eigen"}))["doc"]
    assert (own["profile_id"], own["link"], own["name_hidden"], own["read_aliases"]) == (None, "external", True, [])
    club = (await db[BACKUP_COLLECTION].find_one({"source_id": "verein"}))["doc"]
    assert club["profile_id"] == "profil-2" and "name_hidden" not in club
    # Das Original geht denselben Weg.
    assert (await db.reference_participants.find_one({"id": "eigen"}))["name_hidden"] is True


@pytest.mark.asyncio
async def test_a_participant_linked_after_the_backup_is_hidden_in_the_backup_too(flow):
    db = flow.db
    await _old_league(db)
    await db.reference_participants.insert_one({"id": "spaeter", "series_id": "alte-saison", "name": "Probe Gamma",
                                                "profile_id": None, "link": "open", "is_club_member": False})
    await backup_team_league(db, reason="probe")
    # Erst nach der Sicherung mit dem eigenen Profil verknüpft - die Kopie kennt das Profil nicht.
    await db.reference_participants.update_one({"id": "spaeter"},
                                               {"$set": {"profile_id": "profil-3", "link": "member"}})

    await account_erasure._series_links(db, ["profil-3"], "2026-12-09T10:00:00+00:00")

    copy = (await db[BACKUP_COLLECTION].find_one({"source_id": "spaeter"}))["doc"]
    assert (copy["link"], copy["name_hidden"]) == ("external", True)


def test_the_backup_is_registered_as_migration_26():
    assert (26, "team_league_backup_2025") in [entry[:2] for entry in migrations.MIGRATIONS]
