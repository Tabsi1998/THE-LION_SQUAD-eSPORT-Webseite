"""Zwei-Faktor im Adminbereich: Pflicht nur mit Schalter, ab Werk empfohlen (#2954).

Der Schalter ``enforce_admin_mfa`` (Einstellungen „auth“) ist aus: Admins ohne 2FA kommen überall hin, wo bisher die
bestätigte Zwei-Faktor-Anmeldung verlangt war - Bereiche, Löschen, Zahlungen, Superadmin-Einstellungen. Ist er an,
gilt die Pflicht wie seit #291. Die Rechte selbst bleiben gleich: ohne Bereich weiter 403.
"""
import pathlib
import sys

import pytest
import pytest_asyncio
from fastapi import HTTPException

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402

pytestmark = pytest.mark.admin_mfa_switch

MFA_DETAIL = "Für den Adminbereich ist eine bestätigte Zwei-Faktor-Anmeldung erforderlich."

# Bisher nur mit bestätigter 2FA - Bereich Vereinsverwaltung, Finanzen, System, Superadmin, Löschen.
GUARDED = [
    ("get", "/api/documents/admin", 200),
    ("get", "/api/admin/shop/products", 200),
    ("get", "/api/admin/ops/summary", 200),
    ("get", "/api/settings/auth", 200),
    ("delete", "/api/documents/gibt-es-nicht", 404),
]


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def without_second_factor(flow, role: str) -> dict:
    user = await flow.add_user(role=role)
    user.update({"mfa_enabled": False, "auth_mfa_verified": False})
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"mfa_enabled": False}})
    return user


async def set_switch(flow, enforced: bool) -> None:
    await flow.db.settings.update_one({"id": "auth"}, {"$set": {"enforce_admin_mfa": enforced}}, upsert=True)
    from services.admin_mfa_policy import refresh

    await refresh(flow.db, force=True)


@pytest.mark.asyncio
@pytest.mark.parametrize("method,url,expected", GUARDED)
async def test_switch_off_by_default_admin_without_second_factor_gets_in(flow, method, url, expected):
    flow.act_as(await without_second_factor(flow, "superadmin"))

    response = await getattr(flow, method)(url)

    assert response.status_code == expected, response.text


@pytest.mark.asyncio
@pytest.mark.parametrize("method,url,expected", GUARDED)
async def test_switch_on_keeps_the_old_refusal(flow, method, url, expected):
    await set_switch(flow, True)
    flow.act_as(await without_second_factor(flow, "superadmin"))

    response = await getattr(flow, method)(url)

    assert response.status_code == 403
    assert "Zwei-Faktor" in response.json()["detail"]


@pytest.mark.asyncio
async def test_switch_on_admin_with_second_factor_still_gets_in(flow):
    await set_switch(flow, True)
    flow.act_as(await flow.add_user(role="superadmin"))

    response = await flow.get("/api/documents/admin")

    assert response.status_code == 200


@pytest.mark.asyncio
async def test_switch_off_rights_stay_the_same(flow):
    flow.act_as(await without_second_factor(flow, "tournament_admin"))

    club = await flow.get("/api/documents/admin")
    settings = await flow.get("/api/settings/auth")

    assert club.status_code == 403
    assert club.json()["detail"] != MFA_DETAIL
    assert settings.status_code == 403
    assert "Zwei-Faktor" not in settings.json()["detail"]


@pytest.mark.asyncio
async def test_only_the_superadmin_changes_the_switch(flow):
    flow.act_as(await flow.add_user(role="club_admin"))

    response = await flow.put("/api/settings/auth", json={"enforce_admin_mfa": True})

    assert response.status_code == 403
    stored = await flow.db.settings.find_one({"id": "auth"}) or {}
    assert "enforce_admin_mfa" not in stored


@pytest.mark.asyncio
async def test_superadmin_turns_the_duty_on_and_it_applies_at_once(flow):
    flow.act_as(await flow.add_user(role="superadmin"))
    before = await flow.get("/api/settings/auth")

    response = await flow.put("/api/settings/auth", json={"enforce_admin_mfa": True})
    flow.act_as(await without_second_factor(flow, "club_admin"))
    refused = await flow.get("/api/documents/admin")

    assert before.json()["enforce_admin_mfa"] is False
    assert response.status_code == 200, response.text
    assert response.json()["enforce_admin_mfa"] is True
    assert refused.status_code == 403
    audit = await flow.db.audit_logs.find_one({"action": "settings.auth.update"}, {"_id": 0})
    assert audit is not None


@pytest.mark.asyncio
async def test_superadmin_without_second_factor_cannot_lock_themselves_out(flow):
    flow.act_as(await without_second_factor(flow, "superadmin"))

    response = await flow.put("/api/settings/auth", json={"enforce_admin_mfa": True})

    assert response.status_code == 400
    stored = await flow.db.settings.find_one({"id": "auth"}) or {}
    assert stored.get("enforce_admin_mfa") is not True


@pytest.mark.asyncio
async def test_switch_is_not_public(flow):
    flow.act_as(None)

    response = await flow.get("/api/settings/public")
    branding = await flow.get("/api/settings/branding")

    for answer in (response, branding):
        if answer.status_code == 200:
            assert "enforce_admin_mfa" not in answer.text


@pytest.mark.asyncio
async def test_mfa_status_says_recommended_or_required(flow):
    flow.act_as(await without_second_factor(flow, "club_admin"))

    off = (await flow.get("/api/auth/mfa/status")).json()
    await set_switch(flow, True)
    on = (await flow.get("/api/auth/mfa/status")).json()

    assert (off["required_for_admin"], off["recommended_for_admin"]) == (False, True)
    assert (on["required_for_admin"], on["recommended_for_admin"]) == (True, False)


@pytest.mark.asyncio
async def test_require_role_and_require_super_follow_the_switch(flow):
    from auth import require_role, require_super

    user = await without_second_factor(flow, "superadmin")
    await set_switch(flow, False)  # wie ``get_current_user`` vor jeder Anfrage
    role_dep, super_dep = require_role("club_admin"), require_super()
    assert await role_dep(user=user) is user  # aus: kein Fehler
    assert await super_dep(user=user) is user

    await set_switch(flow, True)
    for dep in (role_dep, super_dep):
        with pytest.raises(HTTPException) as refused:
            await dep(user=user)
        assert refused.value.status_code == 403


@pytest.mark.asyncio
async def test_release_upload_follows_the_switch(flow, monkeypatch):
    from routes import admin_routes

    monkeypatch.setattr(admin_routes, "upload_token_matches", lambda presented: False)
    monkeypatch.setattr(admin_routes, "upload_token_problem", lambda presented: None)

    class NoToken:
        headers: dict = {}

    user = await without_second_factor(flow, "club_admin")
    await set_switch(flow, False)
    assert await admin_routes._release_uploader(NoToken(), user) == f"admin:{user['id']}"

    await set_switch(flow, True)
    with pytest.raises(HTTPException) as refused:
        await admin_routes._release_uploader(NoToken(), user)
    assert refused.value.status_code == 403


def test_needs_mfa_without_a_person_stays_true():
    from services.admin_mfa_policy import reset_for_tests
    from services.permissions import needs_mfa

    reset_for_tests(False)
    assert needs_mfa(None) is True
    assert needs_mfa({"role": "superadmin"}) is False
    reset_for_tests(True)
    assert needs_mfa({"role": "superadmin"}) is True
    assert needs_mfa({"role": "superadmin", "mfa_enabled": True, "auth_mfa_verified": True}) is False


def test_unread_switch_errs_on_the_strict_side():
    from services.admin_mfa_policy import admin_mfa_enforced, reset_for_tests

    reset_for_tests(None)
    assert admin_mfa_enforced() is True


@pytest.mark.parametrize("value", ["yes", "false", 0, 1, None, [], {}])
def test_invalid_stored_switch_errs_on_the_strict_side(value):
    """Steht im Feld etwas anderes als true/false (z. B. per Hand in der DB), gilt die Pflicht (#2954, QA)."""
    from services.admin_mfa_policy import stored_value

    assert stored_value({"enforce_admin_mfa": value}) is True


def test_missing_stored_switch_keeps_the_default_off():
    from services.admin_mfa_policy import stored_value

    assert stored_value(None) is False
    assert stored_value({}) is False
    assert stored_value({"enforce_admin_mfa": True}) is True
    assert stored_value({"enforce_admin_mfa": False}) is False
