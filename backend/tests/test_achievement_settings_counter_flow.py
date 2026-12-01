"""„Auf dem Laufenden“ zählt erst, wenn die Person ihre Benachrichtigungen selbst speichert (Fabian): Die Registrierung setzt
Vorgaben in ``notification_preferences`` - bisher bekam damit jedes neue Konto den Erfolg sofort. Wie bei „Datenbewusst“
zählt jetzt ein eigener Zeitstempel. Wer den Erfolg schon hat, behält ihn."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
import badges  # noqa: E402
from services import achievement_counters as counters  # noqa: E402
from services.notification_preferences import new_account_preferences  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        await badges.seed_badges()
        yield instance
    finally:
        await shutdown()


async def saved(user_id: str) -> int:
    return (await counters.compute(user_id, {"notification_prefs_saved"}, legacy=False))["notification_prefs_saved"]


@pytest.mark.asyncio
async def test_auf_dem_laufenden_zaehlt_erst_mit_eigenem_speichern(flow):
    me = await flow.add_user(name="Neuling")
    # Wie nach der Registrierung: die Vorgaben stehen schon da.
    await flow.db.users.update_one({"id": me["id"]}, {"$set": {"notification_preferences": new_account_preferences(True)}})
    assert await saved(me["id"]) == 0, "die Vorgabe der Registrierung zählt nicht"
    flow.act_as(me)
    # Etwas anderes speichern ändert nichts.
    assert (await flow.patch("/api/users/me", json={"bio": "Hallo"})).status_code == 200
    assert await saved(me["id"]) == 0
    res = await flow.patch("/api/users/me", json={"notification_preferences": {**new_account_preferences(True), "push_news": False}})
    assert res.status_code == 200 and res.json()["notification_prefs_saved_at"]
    assert await saved(me["id"]) == 1
    await badges.evaluate_user_progress(me["id"], {"profile"})
    assert await flow.db.user_achievements.find_one({"user_id": me["id"], "tier_code": "notifications_1"})


@pytest.mark.asyncio
async def test_wer_ihn_schon_hat_behaelt_ihn(flow):
    old = await flow.add_user(name="Altbestand")
    await flow.db.users.update_one({"id": old["id"]}, {"$set": {"notification_preferences": new_account_preferences(False)}})
    await badges.award_achievement(old["id"], "notifications_1")
    await badges.evaluate_user_progress(old["id"])
    assert await flow.db.user_achievements.find_one({"user_id": old["id"], "tier_code": "notifications_1"})


def test_der_zeitstempel_faellt_beim_loeschen_des_kontos_weg():
    from services.account_erasure import profile_fields_to_clear
    assert "notification_prefs_saved_at" in profile_fields_to_clear()
