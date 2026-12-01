"""Nachträge nach der Reparatur toter Erfolge (Fabian): Was durch die Reparatur rückwirkend zusteht - Mitgliedskarte,
App-Nutzer, Kalender im Griff -, kommt still: keine Einzel-Meldung, kein Laufband, keine Discord-Gratulation, kein Erfolg
der Woche. Am Ende bekommt jede Person höchstens EINE Glocke („Du hast X Erfolge nachträglich bekommen“), ohne Push.
Neue Vergaben danach melden sich wie immer. Gestartet wird über den stillen Modus der Neuberechnung (#2340)."""
import io
import pathlib
import sys
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from models import now_utc  # noqa: E402
import badges  # noqa: E402
from services import achievement_queue, achievement_recount as recount, achievement_triggers as triggers  # noqa: E402
from services import achievement_visibility as visibility  # noqa: E402

MARKER = "test-nachtrag"
REPAIRED = {"app_user_1", "app_user_2", "app_user_3", "member_card_1", "calendar_sub_1"}


@pytest_asyncio.fixture
async def flow(monkeypatch):
    instance, shutdown = make_flow()
    monkeypatch.setattr(achievement_queue, "EVAL_DELAY_SECONDS", -1)
    monkeypatch.setattr(achievement_queue, "BUNDLE_WINDOW_SECONDS", -1)
    triggers.reset_memo()
    try:
        await badges.seed_badges()
        visibility.reset_rarity_cache()
        yield instance
    finally:
        await recount.wait_for_jobs()
        triggers.reset_memo()
        await shutdown()


async def drain():
    for _ in range(8):
        if not (await achievement_queue.process_queue())["evaluated"]:
            break
    await achievement_queue.flush_awards()


async def with_old_claims(flow, name: str) -> dict:
    """Ein Mitglied, dem die reparierten Erfolge längst zustehen: 31 Tage App mit Push, Kartenscan beim Einlass,
    abgerufener Kalender-Link."""
    user = await flow.add_user(name=name)
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"privacy_public_profile": True, "privacy_achievements_public": True}})
    await flow.db.memberships.insert_one({"user_id": user["id"], "member_status": "active"})
    first = datetime(2026, 8, 1, 10, 0, tzinfo=timezone.utc)
    await flow.db.refresh_tokens.insert_many([
        {"id": f"rt-{user['id']}-{i}", "jti": f"j-{user['id']}-{i}", "user_id": user["id"], "client": "mobile",
         "created_at": first + timedelta(days=i), "expires_at": now_utc() + timedelta(days=90)} for i in range(31)])
    await flow.db.mobile_push_tokens.insert_one({"token": f"ExponentPushToken[{user['id']}]", "user_id": user["id"], "enabled": True})
    await flow.db.meeting_admissions.insert_one({"meeting_id": 1, "member_id": 7, "user_id": user["id"], "state": "present"})
    await flow.db.calendar_feed_tokens.insert_one({"user_id": user["id"], "token_hash": f"h-{user['id']}", "created_at": now_utc(), "last_used_at": now_utc()})
    return user


@pytest.mark.asyncio
async def test_nachtraege_kommen_still_und_am_ende_eine_glocke(flow):
    paula = await with_old_claims(flow, "Paula")
    assert (await recount.begin_backfill(flow.db, marker=MARKER)).startswith("silent backfill on, 1 accounts queued; week ")
    await achievement_queue.sweep(everyone=True)
    await drain()
    got = {a["tier_code"]: a async for a in flow.db.user_achievements.find({"user_id": paula["id"]}, {"_id": 0})}
    assert REPAIRED <= set(got)
    assert all(got[code].get("recount") is True and got[code].get("recount_id") == MARKER for code in REPAIRED)
    # Still: keine Einzel-Meldung (Postfach, Push, Discord), kein Laufband, kein Erfolg der Woche.
    assert await flow.db.achievement_outbox.count_documents({"user_id": paula["id"]}) == 0
    assert await flow.db.notifications.count_documents({"user_id": paula["id"], "kind": {"$in": ["achievement", "level"]}}) == 0
    assert not [row for row in await visibility.recent_unlocks(flow.db, 50) if row["tier_code"] in REPAIRED]
    start, end, _key = visibility.week_window(now_utc() + timedelta(days=7))
    week = await visibility._pick_week_award(flow.db, start, end)
    assert week is None or week["tier_code"] not in REPAIRED

    # Abschluss: je Person EINE Glocke, ohne Push - auch beim zweiten Lauf nicht doppelt.
    assert (await recount.finish(flow.db))["status"] == "done"
    assert (await recount.finish(flow.db))["status"] == "done"
    bells = await flow.db.notifications.find({"user_id": paula["id"], "kind": recount.NOTIFY_KIND}, {"_id": 0}).to_list(10)
    assert len(bells) == 1
    count = await flow.db.user_achievements.count_documents({"user_id": paula["id"], "recount_id": MARKER})
    assert bells[0]["title"] == "Erfolge nachgetragen" and bells[0]["body"] == f"Du hast {count} Erfolge nachträglich bekommen."
    assert bells[0]["meta"]["no_push"] is True and bells[0]["meta"]["dedupe_key"] == f"{recount.NOTIFY_KIND}:{MARKER}"


@pytest.mark.asyncio
async def test_nach_dem_abschluss_melden_sich_neue_vergaben_wie_immer(flow):
    await with_old_claims(flow, "Paula")
    await recount.begin_backfill(flow.db, marker=MARKER)
    await drain()
    await recount.finish(flow.db)
    # Ein neues Mitglied öffnet seine Karte erst jetzt: ganz normal gemeldet.
    neu = await flow.add_user(name="Neu")
    await flow.db.memberships.insert_one({"user_id": neu["id"], "member_status": "active"})
    flow.act_as(neu)
    assert (await flow.get("/api/account/member-card")).json()["status"] == "valid"
    await drain()
    award = await flow.db.user_achievements.find_one({"user_id": neu["id"], "tier_code": "member_card_1"}, {"_id": 0})
    assert award and not award.get("recount")
    assert await flow.db.notifications.count_documents({"user_id": neu["id"], "kind": "achievement"}) == 1


@pytest.mark.asyncio
async def test_eine_laufende_neuberechnung_nimmt_die_nachtraege_mit(flow):
    await with_old_claims(flow, "Paula")
    assert (await recount.begin(flow.db)).startswith("silent mode on")
    generation = (await flow.db.settings.find_one({"id": recount.SETTING_ID}))["generation"]
    assert (await recount.begin_backfill(flow.db, marker=MARKER)).startswith("recheck")
    doc = await flow.db.settings.find_one({"id": recount.SETTING_ID}, {"_id": 0})
    assert doc["marker"] == recount.MARKER and doc["generation"] == generation + 1 and MARKER in doc["rechecked_for"]
    assert await recount.begin_backfill(flow.db, marker=MARKER) == f"already rechecked for {MARKER}"


@pytest.mark.asyncio
async def test_ein_zweiter_nachtrag_beginnt_neu_und_dieselbe_kennung_nur_einmal(flow):
    await with_old_claims(flow, "Paula")
    await recount.begin(flow.db)
    await drain()
    await recount.finish(flow.db)
    assert (await recount.begin_backfill(flow.db, marker=MARKER)).startswith("silent backfill on")
    doc = await flow.db.settings.find_one({"id": recount.SETTING_ID}, {"_id": 0})
    assert doc["active"] is True and doc["kind"] == "backfill" and "finish" not in doc
    assert doc["history"][0]["marker"] == recount.MARKER, "der Stand der vorigen bleibt nachlesbar"
    assert await recount.begin_backfill(flow.db, marker=MARKER) == "already present", "dieselbe Kennung nur einmal - auch während sie läuft"
    await drain()
    await recount.finish(flow.db)
    assert await recount.begin_backfill(flow.db, marker=MARKER) == "already present", "und nach dem Abschluss"


async def old_manual_awards(flow, user_id: str, count: int) -> None:
    """Erfolge, die jemand schon lange hat (von Hand vergeben) - damit der Nachtrag Folge-Erfolge wie Sammler auslöst."""
    groups = {g["code"]: g async for g in flow.db.achievement_groups.find({}, {"_id": 0})}
    tiers = [t async for t in flow.db.achievements.find({"manual_only": True}, {"_id": 0}).sort("code", 1)
             if not (groups.get(t.get("group_code")) or {}).get("is_negative") and not (groups.get(t.get("group_code")) or {}).get("hidden")
             and not t.get("member_only") and not (groups.get(t.get("group_code")) or {}).get("retired") and not t.get("retired")]
    for tier in tiers[:count]:
        assert await badges.award_achievement(user_id, tier["code"])
    # Das war vor der Reparatur - gemeldet ist es längst. (Die Test-Push schaltet das Gerät ab - wieder an.)
    await flow.db.achievement_outbox.delete_many({})
    await flow.db.notifications.delete_many({})
    await flow.db.mobile_push_tokens.update_many({"user_id": user_id}, {"$set": {"enabled": True}})


@pytest.mark.asyncio
async def test_vor_jeder_auswertung_gestartet_ist_alles_still_auch_folge_erfolge(flow):
    """Wie beim Start (Migrationen laufen vor Planer und erster Anfrage): Nachtrag zuerst, dann App-Start, 15-Minuten-Lauf
    und Nachtlauf - nichts davon meldet sich laut, auch nicht Folge-Erfolge wie Sammler."""
    paula = await with_old_claims(flow, "Paula")
    await old_manual_awards(flow, paula["id"], 6)
    before = {a["tier_code"] async for a in flow.db.user_achievements.find({"user_id": paula["id"]}, {"_id": 0, "tier_code": 1})}
    await recount.begin_backfill(flow.db, marker=MARKER)
    await flow.db.auth_sessions.insert_one({"id": "s", "family_id": "fam-1", "user_id": paula["id"], "client": "mobile",
                                            "created_at": now_utc(), "last_active": now_utc(), "expires_at": now_utc() + timedelta(days=90)})
    await triggers.note_app_day(paula["id"])
    await achievement_queue.sweep(everyone=True)
    await drain()
    await achievement_queue.request_evaluation([paula["id"]], "nightly")
    await drain()
    got = {a["tier_code"]: a async for a in flow.db.user_achievements.find({"user_id": paula["id"]}, {"_id": 0})}
    fresh = set(got) - before
    assert REPAIRED <= fresh and "achievements_unlocked_1" in fresh, "Sammler I kommt als Folge-Erfolg dazu"
    assert all(got[code].get("recount_id") == MARKER for code in fresh), {code: got[code].get("recount_id") for code in fresh}
    assert await flow.db.achievement_outbox.count_documents({}) == 0
    assert await flow.db.notifications.count_documents({"user_id": paula["id"]}) == 0
    assert not [row for row in await visibility.recent_unlocks(flow.db, 50) if row["tier_code"] in fresh]


@pytest.mark.asyncio
async def test_ein_zweiter_aufruf_aendert_nichts(flow):
    await with_old_claims(flow, "Paula")
    await recount.begin_backfill(flow.db, marker=MARKER)
    settings = await flow.db.settings.find({"id": {"$in": [recount.SETTING_ID, visibility.WEEK_SETTING_ID]}}, {"_id": 0}).sort("id", 1).to_list(5)
    queue = await flow.db.achievement_eval_queue.find({}, {"_id": 0}).sort("user_id", 1).to_list(100)
    assert await recount.begin_backfill(flow.db, marker=MARKER) == "already present"
    assert await flow.db.settings.find({"id": {"$in": [recount.SETTING_ID, visibility.WEEK_SETTING_ID]}}, {"_id": 0}).sort("id", 1).to_list(5) == settings
    assert await flow.db.achievement_eval_queue.find({}, {"_id": 0}).sort("user_id", 1).to_list(100) == queue


@pytest.mark.asyncio
async def test_der_nachtrag_rechnet_den_erfolg_der_woche_neu(flow):
    """Eine ältere Wahl mit einem geheimen Erfolg bleibt nicht bis Montag in Kachel und Discord stehen."""
    await with_old_claims(flow, "Paula")
    _start, _end, key = visibility.week_window()
    await flow.db.settings.update_one({"id": visibility.WEEK_SETTING_ID}, {"$set": {
        "id": visibility.WEEK_SETTING_ID, "week_key": key, "award": {"tier_code": "lion_tamer_1", "group_code": "lion_tamer"}}}, upsert=True)
    result = await recount.begin_backfill(flow.db, marker=MARKER)
    assert result.endswith(f"week {key} recomputed")
    week = await flow.db.settings.find_one({"id": visibility.WEEK_SETTING_ID}, {"_id": 0})
    assert week["week_key"] == key and (week["award"] or {}).get("group_code") != "lion_tamer"


@pytest.mark.asyncio
async def test_ohne_konten_gibt_es_nichts_nachzutragen(flow):
    assert await recount.begin_backfill(flow.db, marker=MARKER) == "no accounts - nothing to recount"


@pytest.mark.asyncio
async def test_kommandozeile_startet_den_nachtrag(flow):
    from scripts import achievements_recount as script
    await flow.add_user(name="Jemand")
    out = io.StringIO()
    assert await script.main(["--nachtrag", MARKER], out=out) == 0
    assert "silent backfill on" in out.getvalue()
