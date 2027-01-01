"""Neue Turniere (#3298) im echten Ablauf: Wer ein Spiel im Profil wählt, bekommt beim Öffnen der Anmeldung genau eine
Meldung „Anmeldung offen“ - nicht noch einmal nach Schließen und Wieder-Öffnen, nicht für ein anderes Spiel, nicht mit
abgeschaltetem Thema, nicht mit bestehender Anmeldung, nicht nur auf Einladung, nicht bei Liga-Staffeln, verborgenen Turnieren und vereinsinternen
Turnieren für Nicht-Mitglieder. Auch der Zeitplan und Fast Laps melden."""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402
from models import now_utc  # noqa: E402
from services.notification_preferences import mode_preferences  # noqa: E402

KIND = "tournament_opening"


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def _game(flow, name="EA FC 26", **fields) -> dict:
    game = {"id": new_id(), "slug": f"spiel-{new_id()[:6]}", "name": name, **fields}
    await flow.db.games.insert_one(dict(game))
    return game


async def _follower(flow, *game_ids, name=None) -> dict:
    """Ein Konto, das seine Spiele selbst über die Profil-Route wählt."""
    user = await flow.add_user(name=name)
    flow.act_as(user)
    res = await flow.patch("/api/users/me", json={"followed_game_ids": list(game_ids)})
    assert res.status_code == 200, res.text
    assert res.json()["followed_game_ids"] == list(game_ids)
    return user


async def _open(flow, staff, tournament) -> None:
    flow.act_as(staff)
    res = await flow.post(f"/api/tournaments/{tournament['id']}/status", json={"status": "registration_open"})
    assert res.status_code == 200, res.text


async def _close(flow, staff, tournament) -> None:
    flow.act_as(staff)
    res = await flow.post(f"/api/tournaments/{tournament['id']}/status", json={"status": "registration_closed"})
    assert res.status_code == 200, res.text


async def _openings(flow, user=None) -> list[dict]:
    query = {"kind": KIND, **({"user_id": user["id"]} if user else {})}
    return await flow.db.notifications.find(query, {"_id": 0}).to_list(50)


def _until():
    return (now_utc() + timedelta(days=10)).replace(hour=17, minute=0, second=0, microsecond=0)


@pytest.mark.asyncio
async def test_the_follower_hears_once_and_nobody_else_does(flow):
    fc, kart = await _game(flow, "EA FC 26"), await _game(flow, "Mario Kart World")
    follower = await _follower(flow, fc["id"], name="Fan")
    other_game = await _follower(flow, kart["id"], name="Kart-Fan")
    muted = await _follower(flow, fc["id"], name="Stumm")
    await flow.db.users.update_one({"id": muted["id"]}, {"$set": {
        "notification_preferences": {**mode_preferences("tournament_openings", "off"), "email:tournament_openings": False}}})
    registered = await _follower(flow, fc["id"], name="Schon dabei")
    nobody = await flow.add_user(name="Ohne Spiele")
    staff = await flow.add_staff()
    tournament = await flow.create_tournament(title="FC 26 Cup", status="scheduled", game_id=fc["id"],
                                              registration_open_until=_until().isoformat())
    await flow.register(tournament, registered, status="pending")

    await _open(flow, staff, tournament)

    rows = await _openings(flow)
    assert [row["user_id"] for row in rows] == [follower["id"]], "nur das Konto mit dem Spiel, ohne Anmeldung, mit Thema an"
    row = rows[0]
    assert row["title"] == "Anmeldung offen: FC 26 Cup"
    assert row["body"].startswith("EA FC 26 · bis ")
    assert row["url"] == f"/tournaments/{tournament['slug']}"
    assert row["topic"] == "tournament_openings"
    assert not await _openings(flow, other_game) and not await _openings(flow, muted) and not await _openings(flow, nobody)

    mails_before = await flow.db.mail_jobs.count_documents({"template_key": "tournament_opening"})
    assert mails_before == 1, "genau eine Mail an das Konto mit dem Spiel"

    # Schließen und wieder öffnen: keine zweite Meldung und keine zweite Mail.
    await _close(flow, staff, tournament)
    await _open(flow, staff, tournament)
    assert len(await _openings(flow, follower)) == 1
    mails_after = await flow.db.mail_jobs.count_documents({"template_key": "tournament_opening"})
    assert mails_after == 1


@pytest.mark.asyncio
async def test_invite_only_or_closed_registration_stays_quiet(flow):
    fc = await _game(flow)
    follower = await _follower(flow, fc["id"])
    staff = await flow.add_staff()
    invite = await flow.create_tournament(status="scheduled", game_id=fc["id"], is_invite_only=True)
    switched_off = await flow.create_tournament(status="scheduled", game_id=fc["id"], registration_enabled=False)
    for tournament in (invite, switched_off):
        await _open(flow, staff, tournament)
    assert not await _openings(flow, follower)
    mails = await flow.db.mail_jobs.count_documents({"template_key": "tournament_opening"})
    assert mails == 0


@pytest.mark.asyncio
async def test_the_deadline_is_a_vienna_date(flow):
    from services.date_text import format_moment

    fc = await _game(flow)
    follower = await _follower(flow, fc["id"])
    staff = await flow.add_staff()
    until = _until()
    tournament = await flow.create_tournament(title="Abend-Cup", status="scheduled", game_id=fc["id"],
                                              registration_open_until=until.isoformat())
    await _open(flow, staff, tournament)
    (row,) = await _openings(flow, follower)
    assert row["body"] == f"EA FC 26 · bis {format_moment(until)}"
    mail = await flow.db.mail_jobs.find_one({"template_key": "tournament_opening"}, {"_id": 0})
    assert mail and mail["subject"] == "Anmeldung offen: Abend-Cup"


@pytest.mark.asyncio
async def test_league_staffeln_and_hidden_tournaments_stay_quiet(flow):
    fc = await _game(flow)
    follower = await _follower(flow, fc["id"])
    staff = await flow.add_staff()
    staffel = await flow.create_tournament(status="scheduled", game_id=fc["id"],
                                           league_context={"season_id": "s1", "division_id": "d1", "staffel": "A"})
    hidden = await flow.create_tournament(status="scheduled", game_id=fc["id"], is_public=False)
    from services import tournament_progress
    for tournament in (staffel, hidden):
        await flow.db.tournaments.update_one({"id": tournament["id"]}, {"$set": {"status": "registration_open"}})
        await tournament_progress.status_changed(flow.db, tournament["id"], "scheduled", "registration_open")
    assert not await _openings(flow, follower)
    # Ohne Spiel am Turnier gibt es nichts zu vergleichen.
    loose = await flow.create_tournament(status="scheduled")
    await _open(flow, staff, loose)
    assert not await _openings(flow, follower)


@pytest.mark.asyncio
async def test_a_members_tournament_only_reaches_members(flow):
    fc = await _game(flow)
    guest = await _follower(flow, fc["id"], name="Gast")
    member = await _follower(flow, fc["id"], name="Mitglied")
    await flow.db.memberships.insert_one({"user_id": member["id"], "member_status": "active"})
    staff = await flow.add_staff()
    tournament = await flow.create_tournament(title="Vereinsabend", status="scheduled", game_id=fc["id"], visibility="members")
    await _open(flow, staff, tournament)
    assert [row["user_id"] for row in await _openings(flow)] == [member["id"]]
    assert not await _openings(flow, guest)


@pytest.mark.asyncio
async def test_the_scheduler_opening_tells_too(flow):
    fc = await _game(flow)
    follower = await _follower(flow, fc["id"])
    tournament = await flow.create_tournament(
        title="Zeitplan-Cup", status="scheduled", game_id=fc["id"],
        registration_open_from=(now_utc() - timedelta(minutes=5)).isoformat(),
        registration_open_until=_until().isoformat(),
        start_date=(now_utc() + timedelta(days=12)).isoformat(), end_date=(now_utc() + timedelta(days=12, hours=4)).isoformat())
    from services import scheduler
    await scheduler._safe_status_transitions()
    assert (await flow.db.tournaments.find_one({"id": tournament["id"]}, {"_id": 0, "status": 1}))["status"] == "registration_open"
    assert len(await _openings(flow, follower)) == 1
    await scheduler._safe_status_transitions()
    assert len(await _openings(flow, follower)) == 1


@pytest.mark.asyncio
async def test_a_fast_lap_with_a_game_tells_too(flow):
    f1 = await _game(flow, "F1 25")
    follower = await _follower(flow, f1["id"])
    challenge = {
        "id": new_id(), "slug": f"fastlap-{new_id()[:6]}", "title": "Monza Hotlap", "status": "scheduled", "game_id": f1["id"],
        "visibility": "public", "registration_enabled": True, "online_registration_enabled": True,
        "registration_open_from": (now_utc() - timedelta(minutes=5)).isoformat(),
        "registration_open_until": _until().isoformat(),
        "start_date": (now_utc() + timedelta(days=12)).isoformat(), "end_date": (now_utc() + timedelta(days=14)).isoformat(),
    }
    await flow.db.f1_challenges.insert_one(dict(challenge))
    from services import scheduler
    await scheduler._safe_status_transitions()
    assert (await flow.db.f1_challenges.find_one({"id": challenge["id"]}, {"_id": 0, "status": 1}))["status"] == "registration_open"
    (row,) = await _openings(flow, follower)
    assert row["title"] == "Anmeldung offen: Monza Hotlap" and row["url"] == f"/fastlap/{challenge['slug']}"


@pytest.mark.asyncio
async def test_only_catalog_games_can_be_followed(flow):
    fc = await _game(flow)
    old = await _game(flow, "Altes Spiel", status="archived")
    user = await flow.add_user()
    flow.act_as(user)
    res = await flow.patch("/api/users/me", json={"followed_game_ids": ["gibt-es-nicht"]})
    assert res.status_code == 422, res.text
    res = await flow.patch("/api/users/me", json={"followed_game_ids": [old["id"]]})
    assert res.status_code == 422, res.text
    res = await flow.patch("/api/users/me", json={"followed_game_ids": [fc["id"], fc["id"], " "]})
    assert res.status_code == 200 and res.json()["followed_game_ids"] == [fc["id"]]
    # Wird ein gewähltes Spiel später archiviert, bleibt es beim nächsten Speichern gültig.
    await flow.db.games.update_one({"id": fc["id"]}, {"$set": {"status": "archived"}})
    res = await flow.patch("/api/users/me", json={"followed_game_ids": [fc["id"]]})
    assert res.status_code == 200, res.text
    res = await flow.patch("/api/users/me", json={"followed_game_ids": []})
    assert res.status_code == 200 and res.json()["followed_game_ids"] == []


@pytest.mark.asyncio
async def test_a_deleted_game_never_blocks_the_choice(flow):
    fc, kart = await _game(flow), await _game(flow, "Mario Kart World")
    user = await _follower(flow, fc["id"], kart["id"])
    # Löschen über die Verwaltung nimmt das Spiel auch aus der Auswahl.
    flow.act_as(await flow.add_staff())
    res = await flow.delete(f"/api/games/{kart['id']}")
    assert res.status_code == 200, res.text
    stored = await flow.db.users.find_one({"id": user["id"]}, {"_id": 0, "followed_game_ids": 1})
    assert stored["followed_game_ids"] == [fc["id"]]
    # Ältere Konten, an denen die Kennung noch steht: Web und App schicken sie mit - das Speichern klappt trotzdem.
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"followed_game_ids": [fc["id"], "geloescht"]}})
    flow.act_as(user)
    res = await flow.patch("/api/users/me", json={"followed_game_ids": ["geloescht"]})
    assert res.status_code == 200 and res.json()["followed_game_ids"] == []
    # Eine fremde, nie gespeicherte Kennung bleibt abgelehnt.
    res = await flow.patch("/api/users/me", json={"followed_game_ids": ["gibt-es-nicht"]})
    assert res.status_code == 422, res.text


@pytest.mark.asyncio
async def test_an_internal_tournament_only_reaches_the_club_office(flow):
    fc = await _game(flow)
    guest = await _follower(flow, fc["id"], name="Gast")
    office = await _follower(flow, fc["id"], name="Vorstand")
    await flow.db.users.update_one({"id": office["id"]}, {"$set": {"role": "club_admin"}})
    staff = await flow.add_staff()
    tournament = await flow.create_tournament(title="Vorstands-Cup", status="scheduled", game_id=fc["id"], visibility="internal")
    await _open(flow, staff, tournament)
    assert [row["user_id"] for row in await _openings(flow)] == [office["id"]]
    assert not await _openings(flow, guest)


@pytest.mark.asyncio
async def test_created_already_open_tells_too(flow):
    fc, f1 = await _game(flow), await _game(flow, "F1 25")
    follower = await _follower(flow, fc["id"], f1["id"])
    flow.act_as(await flow.add_staff())
    created = await flow.post("/api/tournaments", json={
        "title": "Sofort-Cup", "game_id": fc["id"], "status": "registration_open", "visibility": "public", "is_public": True,
        "format": "single_elim", "team_mode": "solo", "team_size": 1, "max_participants": 8,
        "start_date": (now_utc() + timedelta(days=14)).isoformat()})
    assert created.status_code == 200, created.text
    challenge = await flow.post("/api/f1/challenges", json={
        "title": "Sofort-Hotlap", "game_id": f1["id"], "status": "registration_open", "visibility": "public",
        "registration_enabled": True, "registration_open_until": _until().isoformat()})
    assert challenge.status_code == 200, challenge.text
    rows = await _openings(flow, follower)
    assert sorted(row["url"] for row in rows) == sorted([f"/tournaments/{created.json()['slug']}",
                                                         f"/fastlap/{challenge.json()['slug']}"])
