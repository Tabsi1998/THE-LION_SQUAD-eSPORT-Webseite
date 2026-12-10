"""E-Mail von Hand bestätigen (#2880): nur Vereinsverwaltung mit Grund, nie das eigene Konto, Admin-Konten nur durch den
Superadmin, mit Protokolleintrag - und ohne automatische Dolibarr-Zuordnung. Erfundene Daten."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402

REASON = {"reason": "Vor Ort ausgewiesen"}


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def _open_account(flow, name="neu", **extra):
    user = await flow.add_user(name=name)
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"email_verified": False, **extra}})
    return user


async def _stored(flow, user):
    return await flow.db.users.find_one({"id": user["id"]}, {"_id": 0})


@pytest.mark.asyncio
async def test_club_admin_confirms_with_reason_and_log(flow):
    admin = await flow.add_user(role="club_admin", name="verwaltung")
    target = await _open_account(flow)
    await flow.db.email_verification_tokens.insert_one({"id": "t1", "user_id": target["id"], "used": False})
    flow.act_as(admin)

    res = await flow.post(f"/api/users/{target['id']}/confirm-email", json=REASON)
    assert res.status_code == 200, res.text
    stored = await _stored(flow, target)
    assert stored["email_verified"] is True and stored["email_verified_manually"] is True
    assert (await flow.db.email_verification_tokens.find_one({"id": "t1"}))["used"] is True
    rows = await flow.db.audit_logs.find({"target_id": target["id"]}, {"_id": 0}).to_list(5)
    assert [(row["action"], row["actor_id"], row["data"]) for row in rows] == [
        ("user.email_confirmed_by_hand", admin["id"], REASON)]
    assert rows[0]["created_at"]

    again = await flow.post(f"/api/users/{target['id']}/confirm-email", json=REASON)
    assert again.json() == {"ok": True, "already": True}
    assert await flow.db.audit_logs.count_documents({"target_id": target["id"]}) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["player", "moderator", "tournament_admin"])
async def test_other_roles_are_refused(flow, role):
    actor = await flow.add_user(role=role, name="akteur")
    target = await _open_account(flow)
    flow.act_as(actor)

    res = await flow.post(f"/api/users/{target['id']}/confirm-email", json=REASON)
    assert res.status_code == 403
    assert (await _stored(flow, target))["email_verified"] is False


@pytest.mark.asyncio
async def test_never_the_own_account_and_never_without_reason(flow):
    admin = await flow.add_staff()
    target = await _open_account(flow)
    flow.act_as(admin)

    own = await flow.post(f"/api/users/{admin['id']}/confirm-email", json=REASON)
    assert own.status_code == 403
    bare = await flow.post(f"/api/users/{target['id']}/confirm-email", json={"reason": " ok "})
    assert bare.status_code == 422
    assert (await _stored(flow, target))["email_verified"] is False


@pytest.mark.asyncio
async def test_admin_accounts_only_by_superadmin_and_banned_not_at_all(flow):
    club_admin = await flow.add_user(role="club_admin", name="verwaltung")
    boss = await flow.add_staff()
    lead = await _open_account(flow, name="leitung", role="tournament_admin")
    banned = await _open_account(flow, name="gesperrt", is_banned=True)

    flow.act_as(club_admin)
    assert (await flow.post(f"/api/users/{lead['id']}/confirm-email", json=REASON)).status_code == 403
    assert (await flow.post(f"/api/users/{banned['id']}/confirm-email", json=REASON)).status_code == 409

    flow.act_as(boss)
    assert (await flow.post(f"/api/users/{lead['id']}/confirm-email", json=REASON)).status_code == 200


@pytest.mark.asyncio
async def test_no_automatic_dolibarr_link_for_hand_confirmed_accounts(flow):
    from services.dolibarr_sync import try_auto_link

    settings = {"mode": "live", "auto_link_verified_email": True}
    user = {"id": "u1", "email": "vorstand@example.com", "email_verified": True, "email_verified_manually": True}
    assert await try_auto_link(flow.db, settings, user) is None
