"""Mitgliederverzeichnis (#410, #1536): der Eintrag folgt der Mitgliedschaft und der Einwilligung - einen eigenen
Schalter hat das Mitglied nicht mehr, es sieht nur, wie es dasteht; das Alter ist nicht öffentlich; die Verwaltung
kann sperren; endet die Mitgliedschaft (Vorstand oder Dolibarr), geht ein selbst angelegter Eintrag offline."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import dolibarr_sync  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def member(flow, name, status="active", **fields):
    user = await flow.add_user(role="player", name=name)
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"display_name": name.capitalize(), "avatar_url": f"/uploads/{name}.png", "favorite_games": ["Rocket League"], "main_platforms": ["PC"], **fields}})
    await flow.db.memberships.insert_one({"id": f"m-{name}", "user_id": user["id"], "member_status": status, "membership_type": "ordinary"})
    return user


async def own_entry(flow, user, slug):
    """Ein Eintrag, den das Mitglied früher selbst angelegt hat (#410) - so liegen sie noch in der Datenbank."""
    await flow.db.club_member_profiles.insert_one({"id": f"p-{slug}", "slug": slug, "display_name": slug.capitalize(), "gamertag": slug,
                                                   "photo_url": f"/uploads/{slug}.png", "bio": "Hallo", "games": ["F1 25"], "user_id": user["id"],
                                                   "is_active": True, "source": "member"})
    return f"p-{slug}"


@pytest.mark.asyncio
async def test_the_member_only_sees_the_own_entry_and_the_public_card_has_no_age(flow):
    paula = await member(flow, "paula")
    gast = await flow.add_user(role="player", name="gast")
    # Ein redaktionelles Profil mit Geburtsdatum: öffentlich ohne Alter, in der Verwaltung mit.
    await flow.db.club_member_profiles.insert_one({"id": "p-red", "slug": "redaktion", "display_name": "Redaktion", "birth_date": "2000-01-01", "is_active": True})

    flow.act_as(gast)
    assert (await flow.get("/api/membership/me/directory")).json()["eligible"] is False

    flow.act_as(paula)
    own = (await flow.get("/api/membership/me/directory")).json()
    assert own == {"eligible": True, "listed": False, "blocked": False, "editorial": False, "slug": None,
                   "follows_consent": False, "consent_state": None, "anonymous": False,
                   "entry": {"display_name": "Paula", "gamertag": "paula", "photo_url": "/uploads/paula.png", "bio": "", "games": ["Rocket League"], "platforms": ["PC"]}}
    # Eintragen, austragen und selbst pflegen gibt es nicht mehr (#1536).
    assert (await flow.put("/api/membership/me/directory", json={"listed": True})).status_code == 405

    await own_entry(flow, paula, "paula")
    own = (await flow.get("/api/membership/me/directory")).json()
    assert own["listed"] is True and own["slug"] == "paula" and own["entry"]["bio"] == "Hallo"

    flow.act_as(None)
    cards = (await flow.get("/api/membership/profiles")).json()
    mine = next(c for c in cards if c["slug"] == "paula")
    assert mine["gamertag"] == "paula" and mine["photo_url"] == "/uploads/paula.png" and mine["source"] == "member" and mine["role_title"] == "Mitglied"
    # Kein Alter, kein „Level“.
    assert "age" not in mine and "level" not in mine
    editorial = next(c for c in cards if c["slug"] == "redaktion")
    assert "age" not in editorial and "level" not in editorial
    detail = (await flow.get("/api/membership/profiles/paula")).json()
    assert detail["bio"] == "Hallo" and "age" not in detail
    # Ohne Dolibarr gibt es keine Einwilligung und also keine anonyme Zahl.
    assert (await flow.get("/api/membership/count")).json() == {"members": 1, "listed": 2, "anonymous": 0}


@pytest.mark.asyncio
async def test_admin_block_wins_and_an_ended_membership_takes_the_entry_offline(flow):
    paula = await member(flow, "paula")
    profile_id = await own_entry(flow, paula, "paula")

    # Verwaltung: Eintrag erscheint mit Herkunft, Alter nur hier; Sperre nimmt ihn offline.
    admin = await flow.add_user(role="club_admin")
    flow.act_as(admin)
    rows = (await flow.get("/api/membership/profiles/admin/all")).json()
    row = next(r for r in rows if r["id"] == profile_id)
    assert row["source"] == "member" and row["directory_blocked"] is False and "age" in row
    blocked = await flow.patch(f"/api/membership/profiles/admin/{profile_id}", json={"directory_blocked": True})
    assert blocked.status_code == 200 and blocked.json()["is_active"] is False and blocked.json()["directory_blocked"] is True
    flow.act_as(paula)
    assert (await flow.get("/api/membership/me/directory")).json()["blocked"] is True
    flow.act_as(admin)
    assert (await flow.patch(f"/api/membership/profiles/admin/{profile_id}", json={"directory_blocked": False, "is_active": True})).json()["is_active"] is True

    # Der Vorstand beendet die Mitgliedschaft: der Eintrag geht offline, ein redaktionelles Profil nicht.
    await flow.db.club_member_profiles.insert_one({"id": "p-red", "slug": "redaktion", "display_name": "Redaktion", "user_id": paula["id"] + "-x", "is_active": True})
    ended = await flow.put(f"/api/membership/user/{paula['id']}", json={"member_status": "former"})
    assert ended.status_code == 200, ended.text
    assert (await flow.db.club_member_profiles.find_one({"id": profile_id}))["is_active"] is False
    assert (await flow.db.club_member_profiles.find_one({"id": "p-red"}))["is_active"] is True

    # Dasselbe, wenn Dolibarr das Mitglied als ausgetreten meldet.
    otto = await member(flow, "otto")
    await own_entry(flow, otto, "otto")
    await dolibarr_sync.end_membership_of_gone_member(flow.db, {"id": "link-otto", "user_id": otto["id"], "member_key": "verein:1:7", "instance": "verein:1", "status": "verified"})
    assert (await flow.db.club_member_profiles.find_one({"user_id": otto["id"]}))["is_active"] is False
