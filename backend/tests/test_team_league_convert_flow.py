"""Team-Liga ausbauen, Teil 2 (#2025): Startmigration 27 macht aus jeder Team-Liga-Saison genau eine Referenz und leitet
die alten Adressen weiter - über die echten Routen und die Migration.

- Vorher noch einmal sichern (jetzt mit den Namens-Zuordnungen der Teilnehmer).
- Je Saison genau eine Referenz: eine vorhandene Saison-Referenz bleibt unverändert, eine abgeschlossene Saison mit
  Tabelle bekommt den Platz wie beim Saisonabschluss, eine Referenz der Saison wird übernommen, eine laufende Saison
  wird eine laufende Referenz ohne Platz.
- Die Saison merkt sich die Referenz, die Spur ist archiviert, gelöscht wird nichts; ein zweiter Lauf ändert nichts.
- Alte Adressen (auch alte Slugs, Rundenseite, Teilen-Vorschau) führen zur Referenz - nur, wer sie sehen darf.
- Rennliga und Turnierserie bleiben unberührt.
Nur erfundene Namen."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from routes import seo_render_routes  # noqa: E402
from services import account_erasure, migrations, season_close, series_appearances  # noqa: E402
from services.team_league_backup import BACKUP_COLLECTION, backup_team_league, restore_point  # noqa: E402

PUBLIC = "/api/reference-series/public"
OWN = "Probe Löwen"


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def _league(db, lineage_id="liga", visibility="public", **lineage):
    await db.reference_lineages.insert_one({
        "id": lineage_id, "title": "Probe Liga 4vs4", "slug": f"{lineage_id}-slug",
        "slug_history": [f"{lineage_id}-alt"],
        "kind": "team_league", "organizer": "Probe Verband", "label": "4vs4", "game_name": "Probespiel",
        "visibility": visibility, "is_archived": False, "partner_ids": [], **lineage})


async def _season(db, sid, *, status="completed", lineage_id="liga", table=None, visibility="public", **extra):
    await db.reference_series.insert_one({
        "id": sid, "lineage_id": lineage_id, "season": f"Season {sid}", "season_slug": f"season-{sid}",
        "season_slug_history": [f"alt-{sid}"], "status": status, "visibility": visibility, "rules": {},
        "own_teams": [{"name": OWN}], **extra})
    await db.reference_rounds.insert_one({"id": f"{sid}-r1", "series_id": sid, "order": 1, "seq": 1, "status": "scored",
                                          "counts": True, "kind": "regular", "archived_at": None,
                                          "club_day": "2026-05-13"})
    if table:
        await db.reference_standings.insert_one({"series_id": sid, "round_id": f"{sid}-r1", "round_seq": 1,
                                                 "scope": "table", "rows": table})


TABLE = [{"team": "Probe Gegner", "rank": 1}, {"team": OWN, "rank": 2}, {"team": "Probe Dritte", "rank": 3}]


async def _ref(db, rid, **extra):
    await db.references.insert_one({"id": rid, "title": "Probe Liga von Hand", "status": "completed", "is_active": True,
                                    "visibility": "public", "entries": [], "updated_at": "2026-01-01T00:00:00+00:00",
                                    **extra})


async def _migrate(db) -> str:
    return await migrations.migrate_team_league_to_references(db)


# ---------------------------------------------------------------- umwandeln
@pytest.mark.asyncio
async def test_a_finished_season_with_a_table_becomes_a_reference_with_its_place(flow):
    db = flow.db
    await _league(db)
    await _season(db, "s3", table=TABLE)

    result = await _migrate(db)

    assert "1 closed" in result
    series = await db.reference_series.find_one({"id": "s3"}, {"_id": 0})
    ref = await db.references.find_one({"id": series["converted_reference_id"]}, {"_id": 0})
    assert series["reference_id"] == ref["id"] and ref["series_id"] == "s3"
    assert (ref["title"], ref["season"], ref["organizer"], ref["status"]) == (
        "Probe Liga 4vs4", "Season s3", "Probe Verband", "completed")
    team = ref["entries"][0]
    assert (team["team_name"], team["placement"], team["team_count"], team["placement_label"]) == (OWN, 2, 3, "Tabelle")
    lineage = await db.reference_lineages.find_one({"id": "liga"}, {"_id": 0})
    assert lineage["is_archived"] is True and lineage["converted_at"]
    log = await db.audit_logs.find_one({"action": "team_league.converted"}, {"_id": 0})
    assert log["data"]["how"] == "closed" and log["data"]["reference_id"] == ref["id"]
    # Gelöscht wird nichts.
    assert await db.reference_rounds.count_documents({"series_id": "s3"}) == 1
    assert await db.reference_standings.count_documents({"series_id": "s3"}) == 1


@pytest.mark.asyncio
async def test_a_season_with_its_own_reference_keeps_it_unchanged(flow):
    db = flow.db
    await _league(db)
    await _ref(db, "von-hand", placement=4, series_id="s1")
    await _season(db, "s1", table=TABLE, reference_id="von-hand")
    before = await db.references.find_one({"id": "von-hand"}, {"_id": 0})

    assert "1 kept" in await _migrate(db)

    assert await db.references.find_one({"id": "von-hand"}, {"_id": 0}) == before
    assert (await db.reference_series.find_one({"id": "s1"}))["converted_reference_id"] == "von-hand"
    assert await db.references.count_documents({}) == 1


@pytest.mark.asyncio
async def test_a_reference_of_the_season_is_taken_over_instead_of_a_second_one(flow):
    db = flow.db
    await _league(db)
    await _season(db, "s2")  # abgeschlossen, aber ohne Tabelle
    await _ref(db, "zugeordnet", series_id="s2", placement=1)

    assert "1 linked" in await _migrate(db)

    series = await db.reference_series.find_one({"id": "s2"})
    assert (series["reference_id"], series["converted_reference_id"]) == ("zugeordnet", "zugeordnet")
    assert await db.references.count_documents({}) == 1


@pytest.mark.asyncio
async def test_a_running_season_becomes_a_running_reference_without_a_place(flow):
    db = flow.db
    await _league(db)
    await _season(db, "s4", status="active", table=TABLE, visibility="members")

    assert "1 created" in await _migrate(db)

    series = await db.reference_series.find_one({"id": "s4"})
    ref = await db.references.find_one({"id": series["converted_reference_id"]}, {"_id": 0})
    assert (ref["status"], ref["visibility"], ref["series_id"]) == ("active", "members", "s4")
    assert [(entry["team_name"], entry["placement"]) for entry in ref["entries"]] == [(OWN, None)]
    assert series["status"] == "active"  # die Saison selbst bleibt, wie sie war


@pytest.mark.asyncio
async def test_a_second_run_changes_nothing_and_other_kinds_stay_untouched(flow):
    db = flow.db
    await _league(db)
    await _season(db, "s3", table=TABLE)
    await db.reference_lineages.insert_one({"id": "rennen", "title": "Probe Rennliga", "slug": "rennen",
                                            "kind": "racing", "visibility": "public", "is_archived": False})
    await db.reference_series.insert_one({"id": "r26", "lineage_id": "rennen", "season": "2026", "status": "completed"})
    await _migrate(db)
    references = await db.references.find({}, {"_id": 0}).to_list(None)

    result = await _migrate(db)

    assert "1 skipped" in result and "0 created" in result and "0 closed" in result
    assert await db.references.find({}, {"_id": 0}).to_list(None) == references
    assert (await db.reference_lineages.find_one({"id": "rennen"}))["is_archived"] is False
    assert "converted_reference_id" not in await db.reference_series.find_one({"id": "r26"})


@pytest.mark.asyncio
async def test_the_conversion_backs_up_first_including_the_name_aliases(flow):
    db = flow.db
    await _league(db)
    await _season(db, "s3", table=TABLE)
    await db.reference_participants.insert_one({"id": "p1", "series_id": "s3", "name": "Probe Alpha",
                                                "alias_id": "alias-1", "profile_id": "profil-1"})
    await db.reference_aliases.insert_one({"id": "alias-1", "name": "Probe Alpha", "name_normalized": "probealpha",
                                           "game_id": "spiel", "profile_id": "profil-1"})
    await _migrate(db)
    backup = await db[BACKUP_COLLECTION].find_one({"collection": "reference_series", "source_id": "s3"})
    assert backup["reason"] == "migration_2025_teil2" and "converted_reference_id" not in backup["doc"]
    assert await db[BACKUP_COLLECTION].count_documents({"collection": "reference_aliases", "source_id": "alias-1"}) == 1

    # Kontolöschung: die gesicherte Namens-Zuordnung geht wie das Original.
    await account_erasure._series_links(db, ["profil-1"], "2026-12-10T10:00:00+00:00")
    assert await db[BACKUP_COLLECTION].count_documents({"collection": "reference_aliases"}) == 0
    assert await db.reference_aliases.count_documents({}) == 0


@pytest.mark.asyncio
async def test_a_cancelled_season_without_a_table_gets_a_reference_that_says_so(flow):
    db = flow.db
    await _league(db)
    await _season(db, "s5", status="cancelled")
    assert "1 created" in await _migrate(db)
    ref = await db.references.find_one({"series_id": "s5"}, {"_id": 0})
    entry = ref["entries"][0]
    assert (ref["status"], entry["team_name"], entry["placement"], entry["placement_label"]) == (
        "completed", OWN, None, season_close.CANCELLED_LABEL)
    # Herkunft wie beim Saisonabschluss: ein späterer Abschluss schreibt diesen Eintrag fort.
    assert ref["season_close_origin"][entry["id"]]["created"] is True


@pytest.mark.asyncio
async def test_what_was_hidden_stays_hidden(flow):
    db = flow.db
    await _league(db)
    await _season(db, "s6", status="archived", table=TABLE)
    await _league(db, "versteckt", is_archived=True, archived_at="2026-01-01T00:00:00+00:00")
    await _season(db, "s7", lineage_id="versteckt", table=TABLE)

    assert "2 created" in await _migrate(db)

    for sid, path in (("s6", "liga-slug/season-s6"), ("s7", "versteckt-slug/season-s7")):
        ref = await db.references.find_one({"series_id": sid}, {"_id": 0})
        assert ref["is_active"] is False and ref["entries"][0]["placement"] is None
        assert (await flow.get(f"{PUBLIC}/{path}")).status_code == 404
    hidden = await db.reference_lineages.find_one({"id": "versteckt"})
    assert hidden["archived_at"] == "2026-01-01T00:00:00+00:00"


@pytest.mark.asyncio
async def test_a_taken_over_reference_is_never_more_open_than_its_season(flow):
    db = flow.db
    await _league(db)
    await _ref(db, "alt-offen", placement=3)
    await _season(db, "s8", table=TABLE, visibility="members", reference_id="alt-offen")

    assert "1 kept" in await _migrate(db)

    assert (await db.references.find_one({"id": "alt-offen"}))["visibility"] == "members"
    assert (await flow.get(f"{PUBLIC}/liga-slug/season-s8")).status_code == 404
    log = await db.audit_logs.find_one({"action": "team_league.converted"}, {"_id": 0})
    assert log["data"]["tightened"] == ["alt-offen"]


@pytest.mark.asyncio
async def test_a_failing_season_leaves_the_rest_converted_and_runs_again_on_the_next_start(flow, monkeypatch):
    db = flow.db
    await _league(db)
    await _season(db, "s3", table=TABLE)
    await _season(db, "s9", table=TABLE)
    real_close = season_close.close

    async def broken(db_, series, *args, **kwargs):
        if series["id"] == "s9":
            raise RuntimeError("Probe-Fehler")
        return await real_close(db_, series, *args, **kwargs)

    monkeypatch.setattr(season_close, "close", broken)
    with pytest.raises(migrations.MigrationIncomplete):
        await _migrate(db)
    assert (await db.reference_series.find_one({"id": "s3"})).get("converted_reference_id")
    assert not (await db.reference_series.find_one({"id": "s9"})).get("converted_reference_id")
    assert (await db.reference_lineages.find_one({"id": "liga"}))["is_archived"] is False

    monkeypatch.setattr(season_close, "close", real_close)
    result = await _migrate(db)
    assert "1 closed" in result and "1 skipped" in result
    assert (await db.reference_lineages.find_one({"id": "liga"}))["is_archived"] is True
    assert await db.references.count_documents({}) == 2


@pytest.mark.asyncio
async def test_the_way_back_survives_a_partial_failure_and_a_rerun(flow, monkeypatch):
    """QA TAB-310: Ein weiterer Lauf überschreibt die Sicherung nie - der Stand vor der Umwandlung bleibt der Rückweg,
    und was erst die Umwandlung angelegt hat, ist als neu erkennbar."""
    db = flow.db
    await _league(db)
    await _season(db, "s3", table=TABLE)  # bekommt im ersten Lauf eine neue Referenz
    await _season(db, "s4", table=TABLE)  # schließt eine übernommene Referenz ab (Platz 9 → 2)
    await _ref(db, "uebernommen", series_id="s4", placement=9,
               entries=[{"id": "e1", "kind": "team", "team_name": OWN, "placement": 9}])
    await _season(db, "s9", table=TABLE)  # scheitert im ersten Lauf
    # Sicherung aus Teil 1, danach noch eine Änderung: der Rückweg ist der Stand direkt vor der Umwandlung.
    await backup_team_league(db, reason="migration_2025_teil1")
    await db.reference_lineages.update_one({"id": "liga"}, {"$set": {"label": "5vs5"}})
    originals = {("reference_lineages", "liga"): await db.reference_lineages.find_one({"id": "liga"}, {"_id": 0}),
                 ("references", "uebernommen"): await db.references.find_one({"id": "uebernommen"}, {"_id": 0})}
    for sid in ("s3", "s4", "s9"):
        originals[("reference_series", sid)] = await db.reference_series.find_one({"id": sid}, {"_id": 0})
    real_close = season_close.close

    async def broken(db_, series, *args, **kwargs):
        if series["id"] == "s9":
            raise RuntimeError("Probe-Fehler")
        return await real_close(db_, series, *args, **kwargs)

    monkeypatch.setattr(season_close, "close", broken)
    with pytest.raises(migrations.MigrationIncomplete):
        await _migrate(db)
    monkeypatch.setattr(season_close, "close", real_close)
    await _migrate(db)

    assert (await db.references.find_one({"id": "uebernommen"}))["entries"][0]["placement"] == 2
    for (collection, source_id), original in originals.items():
        entry = await db[BACKUP_COLLECTION].find_one({"collection": collection, "source_id": source_id}, {"_id": 0})
        assert restore_point(entry) == original, (collection, source_id)
    assert (await db[BACKUP_COLLECTION].find_one({"source_id": "liga"}))["doc"]["label"] == "4vs4"  # erster Stand
    created = await db.references.find({"team_league_converted_from": {"$exists": True}}, {"_id": 0}).to_list(None)
    assert sorted(ref["team_league_converted_from"] for ref in created) == ["s3", "s9"]
    # Die Referenz aus dem ersten Lauf hat der zweite gesichert - ihr Rückweg heißt: löschen.
    first = next(ref for ref in created if ref["team_league_converted_from"] == "s3")
    entry = await db[BACKUP_COLLECTION].find_one({"collection": "references", "source_id": first["id"]}, {"_id": 0})
    assert restore_point(entry) is None


@pytest.mark.asyncio
async def test_a_season_counts_as_converted_only_after_its_reference_is_tightened(flow, monkeypatch):
    """QA TAB-310: bricht es nach dem Verknüpfen ab, holt der nächste Lauf die Saison nach - die Referenz wird nie
    dauerhaft offener als die Saison."""
    db = flow.db
    await _league(db)
    await _ref(db, "alt-offen", placement=3)
    await _season(db, "s8", table=TABLE, visibility="members", reference_id="alt-offen")
    real = season_close.tighten_references

    async def broken(*_args, **_kwargs):
        raise RuntimeError("Probe-Absturz")

    monkeypatch.setattr(season_close, "tighten_references", broken)
    with pytest.raises(migrations.MigrationIncomplete):
        await _migrate(db)
    assert not (await db.reference_series.find_one({"id": "s8"})).get("converted_reference_id")
    assert await db.audit_logs.count_documents({"action": "team_league.converted"}) == 0

    monkeypatch.setattr(season_close, "tighten_references", real)
    assert "1 kept" in await _migrate(db)
    assert (await db.references.find_one({"id": "alt-offen"}))["visibility"] == "members"
    assert (await db.reference_series.find_one({"id": "s8"}))["converted_reference_id"] == "alt-offen"


# ---------------------------------------------------------------- weiterleiten
@pytest.mark.asyncio
async def test_old_addresses_lead_to_the_reference(flow):
    db = flow.db
    await _league(db)
    await _season(db, "s3", table=TABLE)
    await _migrate(db)
    rid = (await db.reference_series.find_one({"id": "s3"}))["converted_reference_id"]

    for path in ("liga-slug/season-s3", "liga-alt/alt-s3", "liga-slug/season-s3/rounds/1",
                 "liga-slug/season-s3/calendar"):
        response = await flow.get(f"{PUBLIC}/{path}")
        assert response.status_code == 410, (path, response.text)
        assert response.json()["detail"]["moved_to"] == f"/references/{rid}"
    assert (await flow.get(f"/api/references/{rid}")).status_code == 200
    # Eine unbekannte Saison derselben Spur bleibt 404.
    assert (await flow.get(f"{PUBLIC}/liga-slug/gibt-es-nicht")).status_code == 404


@pytest.mark.asyncio
async def test_the_address_does_not_reveal_a_reference_the_visitor_may_not_see(flow):
    db = flow.db
    await _league(db)
    await _season(db, "s4", status="active", table=TABLE, visibility="members")
    await _migrate(db)
    assert (await flow.get(f"{PUBLIC}/liga-slug/season-s4")).status_code == 404


@pytest.mark.asyncio
async def test_the_share_preview_of_an_old_address_shows_the_reference(flow):
    db = flow.db
    await _league(db)
    await _season(db, "s3", table=TABLE)
    await _migrate(db)
    rid = (await db.reference_series.find_one({"id": "s3"}))["converted_reference_id"]
    base = {"site_name": "Probe", "image": None}
    meta = await seo_render_routes.reference_series_meta(db, "liga-slug", "season-s3", base, "https://probe.test")
    assert meta["canonical"].endswith(f"/references/{rid}")


def test_the_conversion_is_registered_as_migration_27():
    assert (27, "team_league_to_references_2025") in [entry[:2] for entry in migrations.MIGRATIONS]


@pytest.mark.asyncio
async def test_the_way_back_keeps_edits_since_part_one_and_a_later_backup_changes_nothing(flow, monkeypatch):
    """Zwischen Teil 1 und Teil 2 von Hand geändert: der Rückweg hält diesen Stand - auch nach Teilfehler,
    Wiederholung und einem späteren Lauf der Sicherung. Neue Referenzen der Umwandlung haben keinen Rückweg-Stand."""
    db = flow.db
    await _league(db)
    for sid in ("s1", "s2", "s3", "s4"):
        await _season(db, sid, table=TABLE)
    await _season(db, "s9", table=TABLE)
    await _ref(db, "zugeordnet", series_id="s2", placement=9)
    await migrations.migrate_team_league_backup(db)
    await db.reference_series.update_one({"id": "s1"}, {"$set": {"season": "Season s1 neu"}})
    originals = {sid: await db.reference_series.find_one({"id": sid}, {"_id": 0})
                 for sid in ("s1", "s2", "s3", "s4", "s9")}
    lineage = await db.reference_lineages.find_one({"id": "liga"}, {"_id": 0})
    real_close = season_close.close

    async def broken(db_, series, *args, **kwargs):
        if series["id"] == "s9":
            raise RuntimeError("Probe-Fehler")
        return await real_close(db_, series, *args, **kwargs)

    monkeypatch.setattr(season_close, "close", broken)
    with pytest.raises(migrations.MigrationIncomplete):
        await _migrate(db)
    monkeypatch.setattr(season_close, "close", real_close)
    await _migrate(db)
    await migrations.migrate_team_league_backup(db)
    rows = {(r["collection"], r["source_id"]): r async for r in db[BACKUP_COLLECTION].find({}, {"_id": 0})}
    for sid, original in originals.items():
        assert restore_point(rows[("reference_series", sid)]) == original, sid
    assert restore_point(rows[("references", "zugeordnet")])["placement"] == 9
    assert restore_point(rows[("reference_lineages", "liga")]) == lineage
    async for ref in db.references.find({"id": {"$ne": "zugeordnet"}}, {"_id": 0, "id": 1}):
        row = rows.get(("references", ref["id"]))
        assert row is None or restore_point(row) is None, ref["id"]


@pytest.mark.asyncio
async def test_appearances_stay_after_the_conversion_but_a_hidden_league_stays_hidden(flow):
    """Einsätze im Profil wie vorher: die umgewandelte Spur zählt weiter, eine schon vorher von Hand archivierte
    bleibt verborgen."""
    db = flow.db
    await _league(db)
    await _league(db, "versteckt", is_archived=True, archived_at="2026-01-01T00:00:00+00:00")
    for sid, lineage_id in (("s3", "liga"), ("s7", "versteckt")):
        await _season(db, sid, table=TABLE, lineage_id=lineage_id)
        await db.reference_participants.insert_one({"id": f"p-{sid}", "series_id": sid, "name": "Probe Alpha",
                                                    "profile_id": "profil-1", "link": "member",
                                                    "default_team": OWN})
        await db.reference_round_results.insert_one({
            "id": f"blatt-{sid}", "round_id": f"{sid}-r1", "series_id": sid, "status": "published",
            "matches": [{"home": OWN, "away": "Probe Gegner", "lineup": [f"p-{sid}"]}]})
    seasons = [await db.reference_series.find_one({"id": sid}, {"_id": 0}) for sid in ("s3", "s7")]
    before = await series_appearances.profile_appearances(db, "profil-1", seasons)
    assert before["s3"]["played"] == 1 and "s7" not in before
    await _migrate(db)
    seasons = [await db.reference_series.find_one({"id": sid}, {"_id": 0}) for sid in ("s3", "s7")]
    assert await series_appearances.profile_appearances(db, "profil-1", seasons) == before
