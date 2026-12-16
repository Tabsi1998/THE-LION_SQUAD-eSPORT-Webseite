"""Prüfkonto für die App-Stores (#3146): auf Knopfdruck, ohne echtes Postfach, nach 60 Tagen von selbst gesperrt."""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from models import now_utc  # noqa: E402
from services import review_account  # noqa: E402
from services.outbound_guard import undeliverable_address  # noqa: E402

URL = "/api/admin/review-account"


@pytest_asyncio.fixture
async def flow(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "review-account-tests-secret-with-at-least-32-characters")
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def as_super(flow) -> dict:
    boss = await flow.add_staff("Vorstand")
    flow.act_as(boss)
    return boss


@pytest.mark.asyncio
async def test_create_shows_credentials_once_and_the_account_can_log_in(flow):
    boss = await as_super(flow)
    response = await flow.post(URL)
    assert response.status_code == 200
    assert response.headers.get("cache-control") == "no-store"
    body = response.json()
    login, password = body["login"], body["password"]
    assert undeliverable_address(login)
    assert len(password) >= 16

    user = await flow.db.users.find_one({"email": login})
    assert user["role"] == "player" and user["roles"] == ["player"]
    assert user["display_name"] == "App Review"
    assert user["email_verified"] is True and user["email_verified_manually"] is True
    assert user["privacy_public_profile"] is False
    assert user["birth_date"] is None and user["first_name"] is None
    assert password not in str(user)
    membership = await flow.db.memberships.find_one({"user_id": user["id"]})
    assert membership["member_status"] == "active" and membership["source"] == "review_account"
    assert "member_number" not in membership

    # Danach nie wieder: der Status kennt weder Passwort noch Kennung.
    status = (await flow.get(URL)).json()
    assert status["exists"] is True and status["locked"] is False
    assert password not in str(status) and login not in str(status)

    audit = await flow.db.audit_logs.find_one({"action": "review_account.create"})
    assert audit["actor_id"] == boss["id"] and password not in str(audit)

    flow.act_as(None)
    logged_in = await flow.post("/api/auth/login", json={"email": login, "password": password})
    assert logged_in.status_code == 200, logged_in.text
    assert logged_in.json()["is_club_member"] is True


@pytest.mark.asyncio
async def test_only_one_account_at_a_time(flow):
    await as_super(flow)
    response_1 = await flow.post(URL)
    assert response_1.status_code == 200
    response_2 = await flow.post(URL)
    assert response_2.status_code == 409


@pytest.mark.asyncio
async def test_only_the_superadmin(flow):
    for role in ("player", "admin"):
        flow.act_as(await flow.add_user(role=role))
        response_3 = await flow.post(URL)
        assert response_3.status_code == 403
        assert (await flow.get(URL)).status_code == 403
    assert await flow.db.users.count_documents({"review_account": True}) == 0


@pytest.mark.asyncio
async def test_lock_blocks_the_login_and_ends_sessions(flow):
    await as_super(flow)
    body = (await flow.post(URL)).json()
    user = await flow.db.users.find_one({"email": body["login"]})
    await flow.db.auth_sessions.insert_one({"user_id": user["id"], "family_id": "f1", "revoked": False})

    locked = await flow.post(f"{URL}/lock")
    assert locked.status_code == 200 and locked.json()["locked"] is True
    session = await flow.db.auth_sessions.find_one({"user_id": user["id"]})
    assert session["revoked"] is True
    assert await flow.db.audit_logs.count_documents({"action": "review_account.lock"}) == 1

    flow.act_as(None)
    denied = await flow.post("/api/auth/login", json={"email": body["login"], "password": body["password"]})
    assert denied.status_code == 403


@pytest.mark.asyncio
async def test_delete_anonymizes_and_allows_a_new_one(flow):
    await as_super(flow)
    first = (await flow.post(URL)).json()
    user = await flow.db.users.find_one({"email": first["login"]})

    deleted = await flow.delete(URL)
    assert deleted.status_code == 200 and deleted.json()["exists"] is False
    gone = await flow.db.users.find_one({"id": user["id"]})
    assert gone["email"] != first["login"] and "review_account" not in gone
    membership = await flow.db.memberships.find_one({"user_id": user["id"]})
    assert membership["member_status"] == "former"
    assert await flow.db.audit_logs.count_documents({"action": "review_account.delete"}) == 1

    assert (await flow.get(URL)).json()["exists"] is False
    response_4 = await flow.post(URL)
    assert response_4.status_code == 200
    response_5 = await flow.delete(URL)
    assert response_5.status_code == 200
    response_6 = await flow.delete(URL)
    assert response_6.status_code == 404


@pytest.mark.asyncio
async def test_locks_itself_after_sixty_days(flow):
    await as_super(flow)
    body = (await flow.post(URL)).json()
    response_7 = await review_account.lock_expired(flow.db)
    assert response_7 == 0

    past = (now_utc() - timedelta(minutes=1)).isoformat()
    await flow.db.users.update_one({"email": body["login"]}, {"$set": {"review_account_expires_at": past}})
    response_8 = await review_account.lock_expired(flow.db)
    assert response_8 == 1
    status = (await flow.get(URL)).json()
    assert status["locked"] is True and status["locked_reason"] == "expired"
    audit = await flow.db.audit_logs.find_one({"action": "review_account.lock"})
    assert audit["actor_id"] == review_account.SYSTEM_ACTOR
    response_9 = await review_account.lock_expired(flow.db)
    assert response_9 == 0


@pytest.mark.asyncio
async def test_expiry_is_sixty_days_out(flow):
    await as_super(flow)
    status = (await flow.post(URL)).json()["status"]
    expires = review_account._parse(status["expires_at"]) - review_account._parse(status["created_at"])
    assert expires == timedelta(days=60)


@pytest.mark.asyncio
async def test_no_mail_goes_to_the_generated_address(flow):
    from email_service import send_mail
    from services.mail_outbox import enqueue_mail

    await as_super(flow)
    login = (await flow.post(URL)).json()["login"]
    queued = await enqueue_mail(to=login, subject="Hallo", html="<p>x</p>")
    assert queued == {"ok": False, "reason": "undeliverable"}
    assert await flow.db.mail_jobs.count_documents({"to": login}) == 0
    sent = await send_mail(login, "Hallo", "<p>x</p>")
    assert sent["reason"] == "undeliverable"


def test_undeliverable_address_only_matches_review_logins():
    assert undeliverable_address("app-review-1a2b3c4d@example.com")
    assert undeliverable_address(" App-Review-1A2B3C4D@Example.com ")
    assert not undeliverable_address("someone@example.com")
    assert not undeliverable_address("app-review-1a2b@lionsquad.at")
    assert not undeliverable_address(None)
