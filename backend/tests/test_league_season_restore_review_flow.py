"""Absage zurücknehmen (#2745) - Funde aus dem Review: Konto löschen und Auskunft, abgebrochenes Zurücknehmen fortsetzen, liegengebliebene
Anträge, der Altweg über das Protokoll, Texte und öffentliche Ansichten. Über die echten Routen, nur erfundene Namen.
"""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from league_application_world import application_world, decide, submitted  # noqa: E402
from league_start_world import ok  # noqa: E402
from models import now_utc  # noqa: E402
from services import league_season_cancel  # noqa: E402
from test_league_season_restore_flow import (  # noqa: E402,F401 - ``flow`` ist die Fixture
    CANCEL_REASON, RESTORE_REASON, cancel, flow, holder, mixed_world, restore, restored_notes, season_url,
)


async def section_rows(flow, user_id: str, key: str) -> list[dict]:
    from routes.dsgvo_routes import _user_data_sections

    _kind, produce = dict(await _user_data_sections(flow.db, user_id))[key]
    return [row async for row in produce()]


# ---------------------------------------------------------------- 1. Konto löschen und Auskunft (P4)

@pytest.mark.asyncio
async def test_an_erased_lead_does_not_come_back_with_the_restore(flow):
    """Wer vor der Absage entschieden und abgesagt hat und dann sein Konto löscht: Seine Kennung steht weder im festgehaltenen Stand
    (``before_cancel``) noch an der Season - und kommt mit dem Zurücknehmen nicht wieder an den Antrag."""
    from services.account_erasure import erase_related

    w = await application_world(flow, teams=1)
    decider = await holder(flow, w["league"]["id"], ["manage", "applications"])
    application = await submitted(flow, w, w["teams"][0])
    ok(await decide(flow, w, application, "accept", tournament_id=w["tid"], actor=decider))
    flow.act_as(decider)
    ok(await flow.post(f"{season_url(w)}/cancel", json={"reason": CANCEL_REASON}))
    # Die Auskunft vor dem Löschen nennt beides: den Antrag (über den festgehaltenen Stand) und die eigene Absage.
    assert application["id"] in [row["id"] for row in await section_rows(flow, decider["id"], "league_applications")]
    cancels = await section_rows(flow, decider["id"], "league_season_cancels")
    assert cancels == [{"season_id": w["season"]["id"], "league_id": w["league"]["id"], "name": w["season"]["name"],
                        "my_steps": [{"action": "cancel", "at": cancels[0]["my_steps"][0]["at"], "reason": CANCEL_REASON}]}]

    await erase_related(flow.db, decider, now_utc().isoformat())

    row = await flow.db.league_applications.find_one({"id": application["id"]}, {"_id": 0})
    assert row["before_cancel"]["decided_by"] is None and row["before_cancel"]["status"] == "accepted"
    assert (await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0}))["cancelled_by"] is None
    ok(await restore(flow, w))
    row = await flow.db.league_applications.find_one({"id": application["id"]}, {"_id": 0})
    assert row["status"] == "accepted" and row["decided_by"] is None
    entry = (await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0}))["cancel_history"][-1]
    assert entry["cancelled_by"] is None and entry["restored_by"] == w["lead"]["id"]
    assert await section_rows(flow, decider["id"], "league_season_cancels") == []


@pytest.mark.asyncio
async def test_an_erased_restorer_leaves_the_history(flow):
    from services.account_erasure import erase_related

    w = await application_world(flow, teams=1)
    other = await holder(flow, w["league"]["id"], ["manage"])
    ok(await cancel(flow, w))
    ok(await restore(flow, w, actor=other))
    assert [step["action"] for step in (await section_rows(flow, other["id"], "league_season_cancels"))[0]["my_steps"]] == ["restore"]
    lead_steps = (await section_rows(flow, w["lead"]["id"], "league_season_cancels"))[0]["my_steps"]
    assert [step["action"] for step in lead_steps] == ["cancel"] and lead_steps[0]["reason"] == CANCEL_REASON

    await erase_related(flow.db, other, now_utc().isoformat())

    entry = (await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0}))["cancel_history"][-1]
    assert entry["restored_by"] is None and entry["cancelled_by"] == w["lead"]["id"] and entry["restore_reason"] == RESTORE_REASON


def test_the_registry_names_the_season_cancels_in_the_export():
    from services import personal_data

    assert "league_season_cancels" in personal_data.PERSONAL["league_applications"].export
    assert "league_seasons" in personal_data.CLUB_CONTENT


# ---------------------------------------------------------------- 2. Abgebrochenes Zurücknehmen fortsetzen (P8)

async def broken_restore(flow, w: dict, monkeypatch, step: str) -> None:
    """Ein Zurücknehmen, das nach der Season abbricht (``step``: ``_restore_staffeln`` bzw. ``_restore_applications``)."""
    import pytest as _pytest

    original = getattr(league_season_cancel, step)

    async def broken(*args, **kwargs):
        raise RuntimeError("Abbruch mitten im Zurücknehmen")

    monkeypatch.setattr(league_season_cancel, step, broken)
    league = await flow.db.leagues.find_one({"id": w["league"]["id"]}, {"_id": 0})
    season = await flow.db.league_seasons.find_one({"id": w["season"]["id"]}, {"_id": 0})
    with _pytest.raises(RuntimeError):
        await league_season_cancel.restore(flow.db, league, season, RESTORE_REASON, w["lead"])
    monkeypatch.setattr(league_season_cancel, step, original)


@pytest.mark.asyncio
async def test_a_broken_restore_is_offered_to_resume_in_plan_page_and_readiness(flow, monkeypatch):
    w = await mixed_world(flow)
    ok(await cancel(flow, w))
    await broken_restore(flow, w, monkeypatch, "_restore_staffeln")
    flow.act_as(w["lead"])

    plan = ok(await flow.get(f"{season_url(w)}/restore-plan"))
    page = ok(await flow.get(season_url(w)))
    readiness = ok(await flow.get(f"{season_url(w)}/readiness"))

    assert plan["resume"] is True and plan["can_restore"] is True and plan["problems"] == []
    assert plan["hints"][0] == league_season_cancel.RESUME
    assert [row["id"] for row in plan["staffeln"]] == [w["tid"]] and plan["applications"] == 4
    assert page["season"]["status"] == "draft" and page["restore_pending"] is True
    assert [row["text"] for row in readiness["warnings"] if row["code"] == "restore_unfinished"] == [league_season_cancel.RESUME_WARNING]

    again = ok(await restore(flow, w))

    assert again["already"] is True and again["staffeln"] == 1 and again["applications"] == 4
    assert len(await restored_notes(flow, w["teams"][0]["captain"])) == 1
    flow.act_as(w["lead"])
    after = ok(await flow.get(f"{season_url(w)}/restore-plan"))
    assert after["resume"] is False and after["can_restore"] is False and after["restored"] is True
    assert ok(await flow.get(season_url(w)))["restore_pending"] is False
    assert not [row for row in ok(await flow.get(f"{season_url(w)}/readiness"))["warnings"] if row["code"] == "restore_unfinished"]


@pytest.mark.asyncio
async def test_a_season_never_cancelled_has_nothing_pending(flow):
    w = await application_world(flow, teams=1)
    flow.act_as(w["lead"])

    assert ok(await flow.get(season_url(w)))["restore_pending"] is False
    assert ok(await flow.get(f"{season_url(w)}/restore-plan"))["resume"] is False
