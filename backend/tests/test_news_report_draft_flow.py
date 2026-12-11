"""News-Entwurf auf Knopfdruck (#1668) über die echten Routen: Turnier, Fast Lap und Serie.

Geprüft wird: erst nach dem Abschluss, nur ein Entwurf je Quelle, nie veröffentlicht, ein bearbeiteter oder schon
veröffentlichter Entwurf wird nicht überschrieben, Vereinsmitglieder stehen im Absatz „Unsere Spieler“, und es stehen nur
Namen drin, die öffentlich sichtbar sind. Nur erfundene Namen."""
import asyncio
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from models import new_id  # noqa: E402
from routes import reference_round_routes  # noqa: E402
from services import migrations, news_report_images, reference_series  # noqa: E402

DRAFTS = "/api/admin/news-drafts"


@pytest_asyncio.fixture
async def flow(monkeypatch, tmp_path):
    instance, shutdown = make_flow()
    monkeypatch.setattr(reference_round_routes, "club_today", lambda: "2026-12-10")
    # Grafiken und Bilder des Veranstalters (Schritt 2) landen als Uploads in einem Wegwerf-Ordner.
    monkeypatch.setattr(news_report_images, "PUBLIC_UPLOAD_DIR", tmp_path / "public")
    instance.uploads = tmp_path / "public"
    try:
        yield instance
    finally:
        await shutdown()


def _duel(match_id: str, tournament_id: str, first: str, second: str, round_: int = 1) -> dict:
    return {
        "id": match_id, "tournament_id": tournament_id, "stage_id": f"stage-{tournament_id}", "stage_number": 1,
        "round": round_, "match_type": "duel", "status": "completed",
        "slots": [{"slot": 1, "registration_id": first, "status": "filled"}, {"slot": 2, "registration_id": second, "status": "filled"}],
        "results": [{"registration_id": first, "rank": 1, "score": 3}, {"registration_id": second, "rank": 2, "score": 1}],
    }


async def _tournament(flow, *, status="completed"):
    """Ein Einzel-Turnier mit drei Spielern, eins davon Vereinsmitglied (Probe Lena), dazu ein Event mit Bild."""
    lena = await flow.add_user(role="player", name="Probe Lena")
    noah = await flow.add_user(role="player", name="Probe Noah")
    mia = await flow.add_user(role="player", name="Probe Mia")
    await flow.db.memberships.insert_one({"id": new_id(), "user_id": lena["id"], "member_status": "active"})
    await flow.db.events.insert_one({"id": "e-lan", "slug": "probe-lan", "name": "Probe-LAN", "location": "Probehalle",
                                     "banner_url": "/api/uploads/probe-lan.webp", "status": "completed", "visibility": "public",
                                     "start_date": "2026-11-20T08:00:00+00:00", "end_date": "2026-11-20T20:00:00+00:00"})
    await flow.db.tournaments.insert_one({
        "id": "t-cup", "slug": "probe-cup", "title": "Probe Cup", "event_id": "e-lan", "status": status, "visibility": "public",
        "is_public": True, "format": "single_elim", "team_mode": "solo", "start_date": "2026-11-20T10:00:00+00:00"})
    await flow.db.tournament_stages.insert_one({"id": "stage-t-cup", "tournament_id": "t-cup", "number": 1,
                                                "stage_type": "single_elimination"})
    await flow.db.tournament_registrations.insert_many([
        {"id": "r-lena", "tournament_id": "t-cup", "user_id": lena["id"], "display_name": "Probe Lena", "status": "checked_in"},
        {"id": "r-noah", "tournament_id": "t-cup", "user_id": noah["id"], "display_name": "Probe Noah", "status": "approved"},
        {"id": "r-mia", "tournament_id": "t-cup", "user_id": mia["id"], "display_name": "Probe Mia", "status": "approved"},
    ])
    await flow.db.matches_v2.insert_many([_duel("m-1", "t-cup", "r-noah", "r-mia"), _duel("m-2", "t-cup", "r-lena", "r-noah", 2)])
    return lena


async def _editor(flow):
    editor = await flow.add_user(role="club_admin", name="Probe Redaktion")
    flow.act_as(editor)
    return editor


@pytest.mark.asyncio
async def test_a_finished_tournament_becomes_exactly_one_unpublished_draft(flow):
    await _tournament(flow)
    await _editor(flow)
    assert (await flow.get(f"{DRAFTS}/tournament/t-cup")).json()["state"] == "none"

    response = await flow.post(DRAFTS, json={"kind": "tournament", "id": "t-cup"})
    assert response.status_code == 200, response.text
    answer = response.json()
    assert answer["state"] == "created"
    post = await flow.db.news_posts.find_one({"id": answer["news_id"]}, {"_id": 0})
    assert post["published"] is False and post["published_at"] is None, "nur ein Entwurf"
    assert post["category"] == "recap" and post["visibility"] == "public"
    assert post["linked_tournament_ids"] == ["t-cup"] and post["linked_event_ids"] == ["e-lan"]
    assert post["banner_url"] == "/api/uploads/probe-lan.webp", "Titelbild aus dem Event"
    assert post["report_source"] == "tournament:t-cup"
    assert "Probe Lena" in post["title"]
    body = post["content"]
    assert "- **Wo:** Probe-LAN, Probehalle" in body and "- **Dabei:** 3 Spieler" in body
    assert "- **1. Platz:** Probe Lena" in body and "(Vereinsmitglied)" in body
    members = body.split("## Unsere Spieler")[1].split("## ")[0]
    assert "Probe Lena" in members and "Probe Noah" not in members
    assert "[Turnierseite](/tournaments/probe-cup)" in body
    assert not post.get("newsletter_sent_at") and not post.get("members_notified_at")

    # Zweiter Klick: derselbe Entwurf, kein zweiter.
    again = (await flow.post(DRAFTS, json={"kind": "tournament", "id": "t-cup"})).json()
    assert again == {**answer, "state": "unchanged"}
    assert await flow.db.news_posts.count_documents({"report_source": "tournament:t-cup"}) == 1
    assert (await flow.get(f"{DRAFTS}/tournament/t-cup")).json()["state"] == "draft"


@pytest.mark.asyncio
async def test_new_data_refreshes_an_untouched_draft_but_never_an_edited_or_published_one(flow):
    await _tournament(flow)
    await _editor(flow)
    news_id = (await flow.post(DRAFTS, json={"kind": "tournament", "id": "t-cup"})).json()["news_id"]

    # Neue Daten (Turnier umbenannt): ein unberührter Entwurf wird aufgefrischt.
    await flow.db.tournaments.update_one({"id": "t-cup"}, {"$set": {"title": "Probe Cup Finale"}})
    refreshed = (await flow.post(DRAFTS, json={"kind": "tournament", "id": "t-cup"})).json()
    assert (refreshed["state"], refreshed["news_id"]) == ("updated", news_id)
    assert "Probe Cup Finale" in (await flow.db.news_posts.find_one({"id": news_id}))["content"]

    # Die Redaktion bearbeitet den Text: ein weiterer Klick öffnet ihn nur.
    edited = await flow.patch(f"/api/news/{news_id}", json={"content": "Eigener Text der Redaktion."})
    assert edited.status_code == 200, edited.text
    await flow.db.tournaments.update_one({"id": "t-cup"}, {"$set": {"title": "Noch ein Name"}})
    kept = (await flow.post(DRAFTS, json={"kind": "tournament", "id": "t-cup"})).json()
    assert (kept["state"], kept["news_id"]) == ("edited", news_id)
    assert (await flow.db.news_posts.find_one({"id": news_id}))["content"] == "Eigener Text der Redaktion."

    # Veröffentlicht: bleibt, wie er ist.
    await flow.db.news_posts.update_one({"id": news_id}, {"$set": {"published": True, "published_at": "2026-12-01T10:00:00+00:00"}})
    published = (await flow.post(DRAFTS, json={"kind": "tournament", "id": "t-cup"})).json()
    assert published["state"] == "published"
    assert (await flow.get(f"{DRAFTS}/tournament/t-cup")).json()["state"] == "published"
    assert await flow.db.news_posts.count_documents({"report_source": "tournament:t-cup"}) == 1


@pytest.mark.asyncio
async def test_no_draft_before_the_end_and_only_for_the_newsroom(flow):
    await _tournament(flow, status="live")
    player = await flow.add_user(role="player", name="Probe Spieler")
    flow.act_as(player)
    assert (await flow.post(DRAFTS, json={"kind": "tournament", "id": "t-cup"})).status_code == 403
    lead = await flow.add_user(role="tournament_admin", name="Probe Turnierleitung")
    flow.act_as(lead)
    assert (await flow.post(DRAFTS, json={"kind": "tournament", "id": "t-cup"})).status_code == 403, "nur Bereich Redaktion"
    await _editor(flow)
    early = await flow.post(DRAFTS, json={"kind": "tournament", "id": "t-cup"})
    assert early.status_code == 409 and "sobald das Turnier beendet ist" in early.json()["detail"]
    assert (await flow.post(DRAFTS, json={"kind": "tournament", "id": "gibt-es-nicht"})).status_code == 404
    assert (await flow.post(DRAFTS, json={"kind": "liga", "id": "t-cup"})).status_code == 422
    assert await flow.db.news_posts.count_documents({}) == 0


@pytest.mark.asyncio
async def test_a_members_only_tournament_gives_a_members_only_draft(flow):
    await _tournament(flow)
    await flow.db.tournaments.update_one({"id": "t-cup"}, {"$set": {"visibility": "members"}})
    await _editor(flow)
    answer = (await flow.post(DRAFTS, json={"kind": "tournament", "id": "t-cup"})).json()
    assert (await flow.db.news_posts.find_one({"id": answer["news_id"]}))["visibility"] == "members"


@pytest.mark.asyncio
async def test_a_fast_lap_names_drivers_like_the_public_leaderboard(flow):
    lena = await flow.add_user(role="player", name="Probe Lena")
    noah = await flow.add_user(role="player", name="Probe Noah")
    await flow.db.users.update_one({"id": lena["id"]}, {"$set": {"privacy_public_profile": True}})
    await flow.db.users.update_one({"id": noah["id"]}, {"$set": {"username": "probe_tag_noah"}})
    await flow.db.memberships.insert_one({"id": new_id(), "user_id": noah["id"], "member_status": "active"})
    await flow.db.f1_challenges.insert_one({"id": "f-spa", "slug": "probe-spa", "title": "Fast Lap Probe", "status": "completed",
                                            "visibility": "public", "start_date": "2026-11-01T10:00:00+00:00",
                                            "end_date": "2026-11-30T20:00:00+00:00", "banner_url": "/api/uploads/spa.webp"})
    await flow.db.f1_tracks.insert_one({"id": "trk-spa", "challenge_id": "f-spa", "name": "Probering", "order_index": 0})
    await flow.db.f1_lap_times.insert_many([
        {"id": new_id(), "challenge_id": "f-spa", "track_id": "trk-spa", "user_id": lena["id"], "time_ms": 91234},
        {"id": new_id(), "challenge_id": "f-spa", "track_id": "trk-spa", "user_id": noah["id"], "time_ms": 92500},
    ])
    await _editor(flow)
    answer = (await flow.post(DRAFTS, json={"kind": "fastlap", "id": "f-spa"})).json()
    assert answer["state"] == "created"
    post = await flow.db.news_posts.find_one({"id": answer["news_id"]}, {"_id": 0})
    body = post["content"]
    assert post["linked_f1_challenge_ids"] == ["f-spa"] and post["banner_url"] == "/api/uploads/spa.webp"
    assert "Probe Lena" in body and "1:31.234" in body
    # Ohne gelistetes Profil steht Noah wie auf der Bestenliste - nie mit dem Anzeigenamen.
    assert "Probe Noah" not in body and "probe_tag_noah" in body
    members = body.split("## Unsere Spieler")[1].split("## ")[0]
    assert "probe_tag_noah" in members and "Podest" in members and "Probe Lena" not in members
    assert "[Fast-Lap-Seite](/fastlap/probe-spa)" in body


@pytest.mark.asyncio
async def test_a_running_fast_lap_has_no_draft(flow):
    await flow.db.f1_challenges.insert_one({"id": "f-live", "title": "Läuft noch", "status": "active", "visibility": "public",
                                            "end_date": "2099-01-01T00:00:00+00:00"})
    await _editor(flow)
    assert (await flow.post(DRAFTS, json={"kind": "fastlap", "id": "f-live"})).status_code == 409


async def _series(flow):
    await migrations.migrate_points_scheme_templates(flow.db)
    admin = await _editor(flow)
    admin_url = "/api/reference-series/admin"
    lineage = (await flow.post(f"{admin_url}/lineages", json={
        "title": "Probe Monatscup", "kind": "series", "organizer": "Probe Liga", "game_name": "Probespiel"})).json()
    series = (await flow.post(f"{admin_url}/series", json={
        "lineage_id": lineage["id"], "season": "2026", "default_time": "20:00",
        "rules": {"points_mode": "scheme", "points_by_place": [10, 8, 6, 4], "tiebreakers": ["wins", "latest_result"]}})).json()
    rounds = {}
    for code, day in (("Q1", "2026-11-01"), ("Q2", "2026-11-08")):
        response = await flow.post(f"{admin_url}/series/{series['id']}/rounds", json={"code": code, "day": day})
        assert response.status_code == 200, response.text
        rounds[code] = response.json()["id"]
    await flow.db.club_member_profiles.insert_one({"id": "profil-alpha", "slug": "probe-alpha", "display_name": "Probe Alpha",
                                                   "is_active": True})
    await flow.db.reference_participants.insert_many([
        {"series_id": series["id"], "id": "p-alpha", "name": "Probe Alpha", "link": "member", "profile_id": "profil-alpha",
         "is_club_member": True, "name_hidden": False},
        {"series_id": series["id"], "id": "p-beta", "name": "Fremd Beta", "link": "external", "is_club_member": False,
         "name_hidden": False},
        {"series_id": series["id"], "id": "p-gamma", "name": "Versteckt Gamma", "link": "external", "is_club_member": False,
         "name_hidden": True},
    ])
    for code, order in {"Q1": ["p-beta", "p-alpha", "p-gamma"], "Q2": ["p-alpha", "p-gamma", "p-beta"]}.items():
        await flow.db.reference_round_results.insert_one({
            "id": f"blatt-{code}", "series_id": series["id"], "round_id": rounds[code], "status": "published",
            "rows": [{"participant_id": pid, "place": place} for place, pid in enumerate(order, start=1)]})
        await flow.db.reference_rounds.update_one({"id": rounds[code]}, {"$set": {"status": "scored"}})
    stored = await flow.db.reference_series.find_one({"id": series["id"]}, {"_id": 0})
    await reference_series.recompute_standings(flow.db, stored)
    return admin, lineage, series


@pytest.mark.asyncio
async def test_a_completed_series_draft_shows_only_public_names(flow):
    _, lineage, series = await _series(flow)
    early = await flow.post(DRAFTS, json={"kind": "series", "id": series["id"]})
    assert early.status_code == 409, "erst, wenn die Saison abgeschlossen ist"
    await flow.db.reference_series.update_one({"id": series["id"]}, {"$set": {"status": "completed"}})

    answer = (await flow.post(DRAFTS, json={"kind": "series", "id": series["id"]})).json()
    assert answer["state"] == "created"
    post = await flow.db.news_posts.find_one({"id": answer["news_id"]}, {"_id": 0})
    body = post["content"]
    assert "Probe Monatscup 2026" in post["title"] or "Probe Monatscup 2026" in body
    assert "Versteckt Gamma" not in body and "Versteckt Gamma" not in post["title"], "ausgeblendete Namen nie"
    assert "- **1. Platz:** [Probe Alpha](/members/probe-alpha) – 18 Punkte (Vereinsmitglied)" in body, "Profil verlinkt"
    assert "- **Wo:** veranstaltet von Probe Liga" in body
    assert "- **Wann:** So 1. – So 8. November 2026" in body
    members = body.split("## Unsere Spieler")[1].split("## ")[0]
    assert "Probe Alpha" in members and "Fremd Beta" not in members
    assert f"[Serienseite](/references/series/{lineage['slug']}/{series['season_slug']})" in body
    assert post["published"] is False and post["report_source"] == f"series:{series['id']}"


@pytest.mark.asyncio
async def test_two_clicks_at_once_still_give_one_draft(flow):
    """Der eindeutige Index auf ``report_source`` hält auch zwei gleichzeitige Klicks auf einen Entwurf."""
    if not flow.real_mongo:
        pytest.skip("Indizes gibt es nur auf echtem MongoDB (FLOW_MONGO_URL)")
    await _tournament(flow)
    await _editor(flow)
    first, second = await asyncio.gather(
        flow.post(DRAFTS, json={"kind": "tournament", "id": "t-cup"}),
        flow.post(DRAFTS, json={"kind": "tournament", "id": "t-cup"}))
    assert first.status_code == 200 and second.status_code == 200, (first.text, second.text)
    assert first.json()["news_id"] == second.json()["news_id"]
    assert await flow.db.news_posts.count_documents({"report_source": "tournament:t-cup"}) == 1


async def _racing(flow):
    """Rennserie mit drei Vereinsfahrern und Vereinsteams (Setup aus dem Seitentest), dazu die Vorsaison 2025."""
    from test_reference_series_racing_page_flow import _series as add_series, _setup as racing_setup

    admin, lineage, series, rounds = await racing_setup(flow)
    await flow.db.reference_rounds.update_one({"id": rounds["R3"]}, {"$set": {"status": "cancelled"}})
    await flow.db.reference_series.update_one({"id": series["id"]}, {"$set": {"status": "completed"}})
    before = await add_series(flow, lineage["id"], "2025", tier="F1", status="completed")
    await flow.db.reference_participants.insert_one({"series_id": before["id"], "id": "alt-lion1", "name": "Probe Lion Eins",
                                                     "link": "member", "profile_id": "profil-lion1", "is_club_member": True})
    await flow.db.reference_standings.insert_one({"series_id": before["id"], "scope": "drivers", "round_seq": 9,
                                                  "rows": [{"participant_id": "alt-lion1", "rank": 6}]})
    return admin, lineage, series


@pytest.mark.asyncio
async def test_racing_draft_puts_our_drivers_first(flow):
    """Fabians Muster (#1668, Schritt 1): Vereinsfahrer oben gelobt, verlinkt, mit Rennen, Ausfällen, Team und Vorsaison."""
    _, lineage, series = await _racing(flow)
    answer = (await flow.post(DRAFTS, json={"kind": "series", "id": series["id"]})).json()
    post = await flow.db.news_posts.find_one({"id": answer["news_id"]}, {"_id": 0})
    body = post["content"]
    intro = body.split("## ")[0]
    assert "[Probe Lion Eins](/members/probe-lion-1)" in intro, "das beste Mitglied steht schon im Einstieg"
    assert "Platz 2" in intro or "als 2. auf dem Podest" in intro
    spot = body.split("## Im Blick: Probe Lion Eins")[1].split("## ")[0]
    for line in ("- **Platz:** 2 von 7", "- **Rennen:** 2 von 2", "- **Ausfälle:** keine", "- **Team:** Probe Löwen",
                 "- **Vorsaison:** Platz 6 in 2025 F1 (+4 Plätze)"):
        assert line in spot, line
    assert "Gegenüber der Saison 2025 F1 (Platz 6) ist das 4 Plätze besser." in spot
    members = body.split("## Unsere Spieler")[1].split("## Fahrerwertung")[0]
    assert "[Probe Lion Zwei](/members/probe-lion-2) – Platz 6 von 7 · 12 Punkte · 1 von 2 Rennen · 1 Ausfall." in members
    assert "- **Probe Löwen** – Platz 2 von 4, 55 Punkte" in members, "Vereinsteams in der Teamwertung"
    assert "| **2.** | [**Probe Lion Eins**](/members/probe-lion-1) | **43** | **1** |" in body
    assert "Fremd Versteckt" not in body and "[Fremd Eins]" not in body, "Fremde ohne Link, ausgeblendete gar nicht"


@pytest.mark.asyncio
async def test_own_awards_are_kept_with_the_draft(flow):
    _, lineage, series = await _racing(flow)
    awards = [{"title": "Driver of the Season", "name": "Probe Lion Eins"}, {"title": "Comeback des Jahres", "name": "Jemand Fremdes"},
              {"title": "   ", "name": "leer"}]
    first = (await flow.post(DRAFTS, json={"kind": "series", "id": series["id"], "awards": awards})).json()
    assert first["awards"] == awards[:2], "leere Titel fallen weg"
    body = (await flow.db.news_posts.find_one({"id": first["news_id"]}))["content"]
    assert "- **Driver of the Season:** [Probe Lion Eins](/members/probe-lion-1)" in body, "Name mit Profil wird verlinkt"
    assert "- **Comeback des Jahres:** Jemand Fremdes" in body
    # Ohne Angabe bleiben die gemerkten Auszeichnungen; der Stand nennt sie für den Dialog.
    again = (await flow.post(DRAFTS, json={"kind": "series", "id": series["id"]})).json()
    assert again["state"] == "unchanged" and again["awards"] == awards[:2]
    assert (await flow.get(f"{DRAFTS}/series/{series['id']}")).json()["awards"] == awards[:2]
    # Eine leere Liste nimmt sie heraus.
    cleared = (await flow.post(DRAFTS, json={"kind": "series", "id": series["id"], "awards": []})).json()
    assert cleared["state"] == "updated" and cleared["awards"] == []
    assert "## Auszeichnungen" not in (await flow.db.news_posts.find_one({"id": first["news_id"]}))["content"]
    too_many = await flow.post(DRAFTS, json={"kind": "series", "id": series["id"], "awards": [{"title": "x"}] * 11})
    assert too_many.status_code == 422


def _uploads(flow) -> list[str]:
    return sorted(path.name for path in flow.uploads.glob("*.png")) if flow.uploads.exists() else []


@pytest.mark.asyncio
async def test_graphics_are_drawn_stored_and_reused(flow):
    """Schritt 2: Podest, „Im Blick“ und Tabelle als Grafiken im Entwurf; das Podest ist das Titelbild der Serie. Ein
    zweiter Klick mit denselben Daten legt keine neuen Dateien an."""
    _, lineage, series = await _racing(flow)
    answer = (await flow.post(DRAFTS, json={"kind": "series", "id": series["id"]})).json()
    post = await flow.db.news_posts.find_one({"id": answer["news_id"]}, {"_id": 0})
    images = post["report_images"]
    assert set(images) == {"podium", "member", "table"}
    body = post["content"]
    for key, alt in (("podium", "Podest: Probe Racing 2026 F1"), ("member", "Im Blick: Probe Lion Eins"), ("table", "Fahrerwertung")):
        assert f"![{alt}]({images[key]['url']})" in body, key
    assert body.index(images["podium"]["url"]) < body.index("- **1. Platz:**"), "die Grafik steht am Anfang ihres Abschnitts"
    assert post["banner_url"] == images["podium"]["url"], "Serie: das Podest ist das Titelbild"
    files = _uploads(flow)
    assert len(files) == 3 and all((flow.uploads / name).read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" for name in files)
    assert await flow.db.media_uploads.count_documents({"media_scope": "admin"}) == 3

    again = (await flow.post(DRAFTS, json={"kind": "series", "id": series["id"]})).json()
    assert again["state"] == "unchanged" and _uploads(flow) == files, "gleiche Bilder - keine neuen Dateien"


@pytest.mark.asyncio
async def test_a_tournament_keeps_its_event_banner_and_gets_a_podium_graphic(flow):
    await _tournament(flow)
    await _editor(flow)
    post_id = (await flow.post(DRAFTS, json={"kind": "tournament", "id": "t-cup"})).json()["news_id"]
    post = await flow.db.news_posts.find_one({"id": post_id}, {"_id": 0})
    assert post["banner_url"] == "/api/uploads/probe-lan.webp", "eigenes Titelbild geht vor"
    assert f"({post['report_images']['podium']['url']})" in post["content"]
    assert "member" in post["report_images"], "Probe Lena (Platz 1, Mitglied) bekommt die Karte"


@pytest.mark.asyncio
async def test_without_writable_storage_the_draft_comes_without_graphics(flow, monkeypatch):
    async def broken(*args, **kwargs):
        raise OSError("schreibgeschützt")

    monkeypatch.setattr(news_report_images, "store_png", broken)
    await _tournament(flow)
    await _editor(flow)
    response = await flow.post(DRAFTS, json={"kind": "tournament", "id": "t-cup"})
    assert response.status_code == 200 and response.json()["state"] == "created"
    post = await flow.db.news_posts.find_one({"id": response.json()["news_id"]}, {"_id": 0})
    assert "![" not in post["content"] and post["report_images"] == {}


async def _original(flow, series_id: str, round_id: str, image_id: str, kind: str = "race") -> None:
    from PIL import Image

    from services import reference_originals

    folder = reference_originals.ORIGINAL_DIR
    folder.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (64, 40), (20, 120, 200)).save(folder / f"{image_id}.webp", format="WEBP")
    await flow.db.reference_round_originals.insert_one({
        "id": image_id, "series_id": series_id, "round_id": round_id, "kind": kind, "public": True, "state": "released",
        "storage_key": f"{image_id}.webp", "mime": "image/webp", "width": 64, "height": 40, "position": 1})


@pytest.mark.asyncio
async def test_organizer_images_are_offered_only_when_public_and_copied_as_uploads(flow, monkeypatch, tmp_path):
    from services import reference_originals

    monkeypatch.setattr(reference_originals, "ORIGINAL_DIR", tmp_path / "originals")
    _, lineage, series = await _racing(flow)
    rounds = {item["code"]: item["id"] async for item in flow.db.reference_rounds.find({"series_id": series["id"]}, {"_id": 0})}
    await _original(flow, series["id"], rounds["R1"], "orig-r1")
    url = f"{DRAFTS}/series/{series['id']}/originals"
    # Im Blatt von R1 steht ein ausgeblendeter Name - das Bild könnte ihn zeigen und wird nicht angeboten.
    assert (await flow.get(url)).json() == {"items": []}
    await flow.db.reference_participants.update_one({"id": "p-hidden"}, {"$set": {"name_hidden": False}})
    items = (await flow.get(url)).json()["items"]
    assert [(item["id"], item["caption"]) for item in items] == [("orig-r1", "R1 – Rennen")]

    answer = (await flow.post(DRAFTS, json={"kind": "series", "id": series["id"], "originals": ["orig-r1", "gibt-es-nicht"]})).json()
    assert answer["originals"] == ["orig-r1"], "nur, was öffentlich angeboten wird"
    post = await flow.db.news_posts.find_one({"id": answer["news_id"]}, {"_id": 0})
    copied = post["report_originals"][0]["url"]
    assert copied.startswith("/api/static/uploads/") and "reference-series" not in copied
    assert f"![R1 – Rennen]({copied})" in post["content"].split("## Bilder des Veranstalters")[1]
    # Ohne Angabe bleibt die Auswahl - und die Kopie wird nicht noch einmal abgelegt.
    before = await flow.db.media_uploads.count_documents({})
    again = (await flow.post(DRAFTS, json={"kind": "series", "id": series["id"]})).json()
    assert again["state"] == "unchanged" and again["originals"] == ["orig-r1"]
    assert await flow.db.media_uploads.count_documents({}) == before

    player = await flow.add_user(role="player", name="Probe Gast")
    flow.act_as(player)
    assert (await flow.get(url)).status_code == 403



@pytest.mark.asyncio
async def test_knockout_tournament_names_mode_path_final_and_links_public_members(flow):
    """Schritt 3: Modus in der Kurzinfo, Weg aufs Podest, Endspiel mit Ergebnis - und ein Mitglied mit öffentlichem
    Profil ist auf ``/u/<name>`` verlinkt und als Erwähnung am Entwurf (so zeigt der Editor den Link)."""
    lena = await _tournament(flow)
    await flow.db.users.update_one({"id": lena["id"]}, {"$set": {"privacy_public_profile": True, "username": "probe_lena"}})
    await flow.db.matches_v2.update_many({}, {"$set": {"source": {"engine": "stage"}}})
    await _editor(flow)
    answer = (await flow.post(DRAFTS, json={"kind": "tournament", "id": "t-cup"})).json()
    post = await flow.db.news_posts.find_one({"id": answer["news_id"]}, {"_id": 0})
    body = post["content"]
    assert "- **Modus:** K.-o.-System" in body
    assert "- **Finale:** Probe Lena – Probe Noah 3:1" in body
    assert "[Probe Lena](/u/probe_lena)" in body
    assert post["mentioned_user_ids"] == [lena["id"]], "der Profil-Link gilt als Erwähnung"
    assert "[Probe Noah]" not in body, "Nicht-Mitglieder ohne Link"


@pytest.mark.asyncio
async def test_member_without_public_profile_is_not_linked(flow):
    """Ein einfacher Benutzername (ohne Leerzeichen) wäre verlinkbar - es fehlt nur das öffentliche Profil (TAB-537)."""
    lena = await _tournament(flow)
    await flow.db.users.update_one({"id": lena["id"]}, {"$set": {"username": "probe_lena", "privacy_public_profile": False}})
    await _editor(flow)
    post_id = (await flow.post(DRAFTS, json={"kind": "tournament", "id": "t-cup"})).json()["news_id"]
    post = await flow.db.news_posts.find_one({"id": post_id}, {"_id": 0})
    assert "](/u/" not in post["content"] and post["mentioned_user_ids"] == []


@pytest.mark.asyncio
async def test_swiss_tournament_shows_the_record_of_our_players(flow):
    await _tournament(flow)
    await flow.db.tournaments.update_one({"id": "t-cup"}, {"$set": {"format": "swiss"}})
    await _editor(flow)
    post_id = (await flow.post(DRAFTS, json={"kind": "tournament", "id": "t-cup"})).json()["news_id"]
    body = (await flow.db.news_posts.find_one({"id": post_id}))["content"]
    assert "- **Modus:** Schweizer System" in body
    assert "Finale:" not in body, "kein Endspiel ohne Turnierbaum"
    assert "Sieg" in body.split("## Unsere Spieler")[1] and "Niederlage" in body.split("## Unsere Spieler")[1]


@pytest.mark.asyncio
async def test_tft_series_uses_its_own_words(flow):
    """Turnierserie (TFT): Turniertage statt Rennen, Spieler statt Fahrer, Tagessiege, bester Turniertag."""
    _, lineage, series = await _series(flow)
    await flow.db.reference_series.update_one({"id": series["id"]}, {"$set": {"status": "completed"}})
    await flow.db.reference_standings.update_many({"series_id": series["id"]}, {"$set": {"rows.0.results.0.day_points": 38}})
    answer = (await flow.post(DRAFTS, json={"kind": "series", "id": series["id"]})).json()
    body = (await flow.db.news_posts.find_one({"id": answer["news_id"]}))["content"]
    assert "## Gesamtwertung" in body and "| Platz | Spieler | Punkte | Tagessiege |" in body
    assert "- **Meiste Tagessiege:**" in body
    assert "- **Bester Turniertag:**" in body and "38 Punkte (Q1)" in body
    assert "Turniertage" in body and "Rennen" not in body and "Ausfäll" not in body


# ---------------------------------------------------------------- Befunde aus der Prüfung (TAB-537)

@pytest.mark.asyncio
async def test_the_public_news_answer_hides_the_report_fields(flow):
    """Woher der Entwurf stammt und was die Redaktion dazu gewählt hat, steht nur in der Datenbank - nie in der
    öffentlichen Antwort (Einzel und Liste)."""
    await _tournament(flow)
    await _editor(flow)
    news_id = (await flow.post(DRAFTS, json={"kind": "tournament", "id": "t-cup"})).json()["news_id"]
    report_fields = {"report_source": "tournament:t-cup", "report_fingerprint": "abc", "report_awards": [{"title": "Gestrichen"}],
                     "report_images": {"podium": "/api/uploads/geheim.webp"}, "report_originals": [{"url": "/api/uploads/x.webp"}]}
    await flow.db.news_posts.update_one({"id": news_id}, {"$set": {
        **report_fields, "published": True, "published_at": "2026-12-01T10:00:00+00:00"}})
    post = await flow.db.news_posts.find_one({"id": news_id}, {"_id": 0})

    flow.act_as(None)
    single = await flow.get(f"/api/news/{post['slug']}")
    assert single.status_code == 200, single.text
    listed = (await flow.get("/api/news")).json()
    listed = listed["items"] if isinstance(listed, dict) else listed
    row = next(item for item in listed if item["id"] == news_id)
    for answer in (single.json(), row):
        assert not set(report_fields) & set(answer), sorted(set(report_fields) & set(answer))


@pytest.mark.asyncio
async def test_a_refreshed_draft_follows_a_stricter_source(flow):
    await _tournament(flow)
    await _editor(flow)
    news_id = (await flow.post(DRAFTS, json={"kind": "tournament", "id": "t-cup"})).json()["news_id"]
    assert (await flow.db.news_posts.find_one({"id": news_id}))["visibility"] == "public"

    # Nur die Sichtbarkeit ändert sich - der Text bleibt gleich, trotzdem folgt der Entwurf.
    await flow.db.tournaments.update_one({"id": "t-cup"}, {"$set": {"visibility": "members"}})
    refreshed = (await flow.post(DRAFTS, json={"kind": "tournament", "id": "t-cup"})).json()
    assert refreshed["state"] == "updated"
    assert (await flow.db.news_posts.find_one({"id": news_id}))["visibility"] == "members"

    # Wird die Quelle wieder offen, bleibt der Entwurf so streng, wie er ist - öffnen tut ihn nur die Redaktion.
    await flow.db.tournaments.update_one({"id": "t-cup"}, {"$set": {"visibility": "public"}})
    assert (await flow.post(DRAFTS, json={"kind": "tournament", "id": "t-cup"})).json()["state"] == "unchanged"
    assert (await flow.db.news_posts.find_one({"id": news_id}))["visibility"] == "members"


@pytest.mark.asyncio
async def test_a_hidden_tournament_gives_an_internal_draft(flow):
    await _tournament(flow)
    await flow.db.tournaments.update_one({"id": "t-cup"}, {"$set": {"is_public": False}})
    await _editor(flow)
    answer = (await flow.post(DRAFTS, json={"kind": "tournament", "id": "t-cup"})).json()
    assert (await flow.db.news_posts.find_one({"id": answer["news_id"]}))["visibility"] == "internal"


@pytest.mark.asyncio
async def test_a_name_with_an_at_sign_mentions_nobody(flow):
    """Ein Anmeldename wie „@konto“ markiert nicht das Konto „konto“ - weder beim Anlegen noch beim Speichern im Editor."""
    from services.news_publish import mentioned_user_ids_from_content

    await _tournament(flow)
    bystander = await flow.add_user(role="player", name="probe_fremd")
    await flow.db.tournament_registrations.update_one({"id": "r-noah"}, {"$set": {"display_name": "@probe_fremd /u/probe_fremd"}})
    await _editor(flow)
    news_id = (await flow.post(DRAFTS, json={"kind": "tournament", "id": "t-cup"})).json()["news_id"]
    post = await flow.db.news_posts.find_one({"id": news_id}, {"_id": 0})
    assert "probe_fremd" in post["content"], "der Name steht weiter lesbar da"
    assert bystander["id"] not in (post.get("mentioned_user_ids") or [])
    assert await mentioned_user_ids_from_content(post["content"], []) == []


@pytest.mark.asyncio
async def test_no_previous_season_from_a_stricter_or_archived_season(flow):
    """Der Platz der Vorsaison steht nur im Entwurf, wenn sie mindestens so offen ist wie die jetzige."""
    from services import news_report_sources

    await flow.db.reference_series.insert_many([
        {"id": "s-2025", "lineage_id": "l-cup", "season": "2025", "season_slug": "2025", "status": "completed", "visibility": "public"},
        {"id": "s-2024", "lineage_id": "l-cup", "season": "2024", "season_slug": "2024", "status": "completed", "visibility": "public"},
    ])
    await flow.db.reference_participants.insert_many([
        {"id": f"p-{sid}", "series_id": sid, "link": "member", "profile_id": "profil-alpha"} for sid in ("s-2025", "s-2024")])
    await flow.db.reference_standings.insert_many([
        {"series_id": "s-2025", "scope": "drivers", "round_seq": 3, "rows": [{"participant_id": "p-s-2025", "rank": 4}]},
        {"series_id": "s-2024", "scope": "drivers", "round_seq": 3, "rows": [{"participant_id": "p-s-2024", "rank": 9}]},
    ])
    current = {"id": "s-2026", "lineage_id": "l-cup", "season": "2026", "visibility": "public"}

    async def ranks():
        found = await news_report_sources._previous_ranks(flow.db, current)
        return found[0] if isinstance(found, tuple) else found

    assert await ranks() == {"profil-alpha": 4}
    await flow.db.reference_series.update_one({"id": "s-2025"}, {"$set": {"visibility": "internal"}})
    assert await ranks() == {}, "interne Vorsaison - und nicht stattdessen 2024"
    assert await news_report_sources._previous_ranks(flow.db, {**current, "visibility": "internal"}) not in ({}, ({}, None))
    await flow.db.reference_series.update_one({"id": "s-2025"}, {"$set": {"visibility": "public", "status": "archived"}})
    assert await ranks() == {}, "archivierte Vorsaison"
