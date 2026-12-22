"""Karte „Discord verknüpfen“ in Mein Bereich (#2240): nur solange Discord nicht verknüpft ist, nur wenn die Website
Discord eingerichtet hat, und nach dem Wegklicken 30 Tage nicht - in Web und App gleich, weil der Server es sich merkt."""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from models import now_utc  # noqa: E402
from services.secret_store import encrypt_secret  # noqa: E402

HINT = "/api/me/discord-link-hint"


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def _discord_ready(flow, **extra) -> None:
    await flow.db.settings.update_one({"id": "branding"}, {"$set": {
        "id": "branding", "discord_client_id": "discord-app", "discord_client_secret": encrypt_secret("discord-geheim"), **extra,
    }}, upsert=True)


@pytest.mark.asyncio
async def test_card_shows_until_discord_is_linked(flow):
    await _discord_ready(flow)
    user = await flow.add_user()
    flow.act_as(user)
    shown = await flow.get(HINT)
    assert shown.status_code == 200
    assert shown.json() == {"show": True}

    await flow.db.platform_links.insert_one({"user_id": user["id"], "platform": "discord", "external_id": "123456789012345678", "handle": "paula"})
    linked = await flow.get(HINT)
    assert linked.json() == {"show": False}


@pytest.mark.asyncio
async def test_card_hidden_when_discord_not_set_up_or_switched_off(flow):
    user = await flow.add_user()
    flow.act_as(user)
    missing = await flow.get(HINT)
    assert missing.json() == {"show": False}

    await _discord_ready(flow, disabled_platforms=["discord"])
    off = await flow.get(HINT)
    assert off.json() == {"show": False}


@pytest.mark.asyncio
async def test_close_hides_card_for_thirty_days(flow):
    await _discord_ready(flow)
    user = await flow.add_user()
    flow.act_as(user)
    closed = await flow.post(f"{HINT}/close")
    assert closed.status_code == 200
    assert closed.json() == {"show": False}
    again = await flow.get(HINT)
    assert again.json() == {"show": False}

    stored = await flow.db.users.find_one({"id": user["id"]}, {"_id": 0, "discord_link_hint_closed_at": 1})
    assert stored.get("discord_link_hint_closed_at")

    almost = (now_utc() - timedelta(days=29)).isoformat()
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"discord_link_hint_closed_at": almost}})
    still_hidden = await flow.get(HINT)
    assert still_hidden.json() == {"show": False}

    expired = (now_utc() - timedelta(days=31)).isoformat()
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"discord_link_hint_closed_at": expired}})
    back = await flow.get(HINT)
    assert back.json() == {"show": True}


@pytest.mark.asyncio
async def test_hint_needs_sign_in(flow):
    await _discord_ready(flow)
    flow.act_as(None)
    response = await flow.get(HINT)
    assert response.status_code == 401
    closing = await flow.post(f"{HINT}/close")
    assert closing.status_code == 401


@pytest.mark.asyncio
async def test_after_linking_a_one_time_confirmation(flow):
    """Eben verknüpft (#2240): statt der Karte einmal die Bestätigung - weggeklickt ist sie weg, ohne 30-Tage-Pause."""
    await _discord_ready(flow)
    user = await flow.add_user()
    flow.act_as(user)
    await flow.db.platform_links.insert_one({"user_id": user["id"], "platform": "discord", "external_id": "123456789012345678", "handle": "paula"})
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"discord_link_confirm_pending": True}})
    shown = await flow.get(HINT)
    assert shown.json() == {"show": False, "confirm": True}

    closed = await flow.post(f"{HINT}/close")
    assert closed.json() == {"show": False}
    stored = await flow.db.users.find_one({"id": user["id"]}, {"_id": 0})
    assert "discord_link_confirm_pending" not in stored and "discord_link_hint_closed_at" not in stored
    again = await flow.get(HINT)
    assert again.json() == {"show": False}


@pytest.mark.asyncio
async def test_confirmation_waits_for_the_link_itself(flow):
    """Steht die Markierung, fehlt aber die Verknüpfung (getrennt), gilt wieder die Karte."""
    await _discord_ready(flow)
    user = await flow.add_user()
    flow.act_as(user)
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"discord_link_confirm_pending": True}})
    shown = await flow.get(HINT)
    assert shown.json() == {"show": True}


@pytest.mark.asyncio
async def test_close_with_stale_confirmation_still_pauses_the_card(flow):
    """Markierung steht noch, Discord ist aber wieder getrennt: Ausblenden startet trotzdem die 30-Tage-Pause."""
    await _discord_ready(flow)
    user = await flow.add_user()
    flow.act_as(user)
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"discord_link_confirm_pending": True}})
    closed = await flow.post(HINT + "/close")
    assert closed.json() == {"show": False}
    stored = await flow.db.users.find_one({"id": user["id"]})
    assert stored.get("discord_link_hint_closed_at") and "discord_link_confirm_pending" not in stored
    again = await flow.get(HINT)
    assert again.json() == {"show": False}
