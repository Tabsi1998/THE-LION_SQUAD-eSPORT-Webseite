"""Mindestanzahl (#2614): die Wörter des Servers - Vorschlag für den Grund der Absage und Hinweis an die Leitung.

Das Datum kommt aus der einen Server-Hilfe (``services.date_text.format_moment``, #1307): „Fr 18. Dezember · 18:00“, ohne
„heute“ und „morgen“, denn Grund und Hinweis bleiben stehen und werden später gelesen. Die Fälle der Hilfe selbst prüft
``test_date_text_unit.py``.
"""
import pathlib
import sys
from datetime import datetime, timezone

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from services import event_minimum  # noqa: E402


@pytest.mark.asyncio
async def test_the_lead_notice_names_the_deadline_in_the_fixed_form(monkeypatch):
    """Auch am Tag der Frist steht der Tag da, nicht „heute“ - die Benachrichtigung wird später gelesen."""
    from services import user_notifications

    sent = []

    async def capture(user_id, title, body, **kwargs):
        sent.append(body)
        return {"id": "n1"}

    async def leads(_db):
        return ["lead-1"]

    monkeypatch.setattr(user_notifications, "create_user_notification", capture)
    monkeypatch.setattr(event_minimum, "_lead_ids", leads)
    state = {"count": 8, "have": 5, "deadline": "2026-12-18T17:00:00+00:00", "count_companions": True, "public": True}
    told, complete = await event_minimum._tell_leads(None, {"id": "ev-1", "name": "Silvester"}, state,
                                                     datetime(2026, 12, 18, 17, 5, tzinfo=timezone.utc))
    assert (told, complete) == (1, True)
    assert sent[0].startswith("Silvester: Bis Fr 18. Dezember · 18:00 sind 5 von mindestens 8 Personen angemeldet.")


def test_proposal_never_says_today():
    state = {"count": 8, "have": 5, "deadline": "2026-12-18T17:00:00+00:00", "count_companions": True, "public": True}
    same_day = datetime(2026, 12, 18, 17, 30, tzinfo=timezone.utc)
    assert "heute" not in event_minimum.proposal(state, now=same_day)
    # Im nächsten Jahr gelesen, steht das Jahr dabei - wie überall in der festen Form.
    assert "Fr 18. Dezember 2026 · 18:00" in event_minimum.proposal(state, now=datetime(2027, 1, 2, tzinfo=timezone.utc))


def test_proposal_names_the_numbers_and_the_deadline():
    state = {"count": 8, "have": 5, "deadline": "2026-12-18T17:00:00+00:00", "count_companions": True, "public": True}
    now = datetime(2026, 12, 18, 18, tzinfo=timezone.utc)
    assert event_minimum.proposal(state, now=now) == \
        "Zu wenige Anmeldungen: Bis Fr 18. Dezember · 18:00 waren 5 von mindestens 8 Personen dabei."
    assert event_minimum.proposal({**state, "count_companions": False}, now=now).endswith("5 von mindestens 8 Anmeldungen dabei.")


def test_proposal_without_numbers_when_the_minimum_is_hidden():
    state = {"count": 8, "have": 5, "deadline": "2026-12-18T17:00:00+00:00", "count_companions": True, "public": False}
    assert event_minimum.proposal(state) == event_minimum.PROPOSAL_HIDDEN == "Zu wenige Anmeldungen bis zur Frist."


def test_deadline_must_be_an_hour_before_the_start():
    base = {"has_registration": True, "start_date": "2026-12-31T17:00:00+00:00",
            "min_registrations": {"count": 4, "deadline": "2026-12-31T16:00:00+00:00"}}
    event_minimum.validate(base)
    with pytest.raises(event_minimum.MinimumError) as problem:
        event_minimum.validate({**base, "min_registrations": {"count": 4, "deadline": "2026-12-31T16:00:01+00:00"}})
    assert problem.value.detail == event_minimum.DEADLINE_TOO_LATE


def test_companions_only_count_where_they_are_allowed():
    event = {"allow_companions": False, "min_registrations": {"count": 4, "deadline": "2026-12-18T17:00:00Z", "count_companions": True}}
    assert event_minimum.settings(event)["count_companions"] is False
    assert event_minimum.settings({**event, "allow_companions": True})["count_companions"] is True
