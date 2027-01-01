"""Acht neue Erfolge (#2691): Rückmelder, Abgeholt, App-Serie, Push-Profi, Geehrt, Erste/r im Saal, Kalender-Stammgast,
Rückblick. Je Erfolg: Der Auslöser am Server vergibt ihn, ein zweites Auslösen vergibt nichts doppelt, und der Nachtrag
(``achievements_recount --nachtrag``) holt rückwirkend nach, was die Daten hergeben - still, mit einer Glocke am Ende.
Erste/r im Saal: Zwei Einlässe zugleich ergeben nie zwei Erste. Erfundene Personen, Dolibarr nur als Fake."""
import asyncio
import pathlib
import sys
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from pymongo.errors import DuplicateKeyError

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import achievement_catalog as catalog  # noqa: E402
import achievement_play as play  # noqa: E402
import badges  # noqa: E402
from dolibarr_fake import API_KEY, BASE_URL, FakeDolibarr, member  # noqa: E402
from flow_harness import make_flow, new_id  # noqa: E402
from models import now_utc  # noqa: E402
from services import achievement_counters as counters, achievement_queue, achievement_recount as recount  # noqa: E402
from services import achievement_triggers as triggers, dolibarr_admission, dolibarr_client, dolibarr_identity  # noqa: E402
from services import dolibarr_policy, feedback, member_activity, notification_preferences as notify, prize_service  # noqa: E402
from services import year_review  # noqa: E402
from services.secret_store import encrypt_secret  # noqa: E402

MARKER = "test-nachtrag-2691"
NEW_GROUPS = ["feedback", "app_streak", "calendar_regular", "prize_pickup", "push_pro", "year_review", "honoured", "first_in_hall"]
GV = 5


@pytest_asyncio.fixture
async def flow(monkeypatch):
    instance, shutdown = make_flow()
    monkeypatch.setattr(achievement_queue, "EVAL_DELAY_SECONDS", -1)
    monkeypatch.setattr(achievement_queue, "BUNDLE_WINDOW_SECONDS", -1)
    triggers.reset_memo()
    try:
        await badges.seed_badges()
        yield instance
    finally:
        await recount.wait_for_jobs()
        triggers.reset_memo()
        await shutdown()


@pytest.fixture
def still_clock(monkeypatch):
    """Die Uhr steht still. Tests, die „heute“ (Wien) selbst ausrechnen und dann zählen lassen, kippten sonst, wenn der
    Lauf über Mitternacht geht - der Test rechnet mit dem alten Tag, der Server zählt schon den neuen (#3257)."""
    moment = now_utc()
    monkeypatch.setattr(triggers, "now_utc", lambda: moment)
    monkeypatch.setattr(counters, "now_utc", lambda: moment)
    return moment


@pytest.fixture
def mails(monkeypatch):
    sent = []

    async def send_user_template(user, template_key, category=None, **kwargs):
        sent.append((user.get("id"), template_key))
        return {"ok": True}

    monkeypatch.setattr(notify, "send_user_template", send_user_template)
    return sent


@pytest.fixture
def fake(monkeypatch):
    instance = FakeDolibarr()
    monkeypatch.setattr(dolibarr_client, "_transport", instance.transport())
    monkeypatch.setattr(dolibarr_client, "RETRY_PAUSES", (0, 0))
    monkeypatch.setattr(dolibarr_policy, "club_today", lambda: instance.today)
    dolibarr_identity.reset_cache()
    return instance


async def drain():
    for _ in range(8):
        if not (await achievement_queue.process_queue())["evaluated"]:
            break
    await achievement_queue.flush_awards()


async def value(user_id: str, key: str) -> int:
    return (await counters.compute(user_id, {key}, legacy=False))[key]


async def earned(flow, user_id: str, group: str) -> list[str]:
    rows = await flow.db.user_achievements.find({"user_id": user_id, "tier_code": {"$regex": f"^{group}_\\d+$"}}, {"_id": 0, "tier_code": 1}).to_list(50)
    return sorted(row["tier_code"] for row in rows)


async def queued_sources(flow, user_id: str) -> list[str]:
    entry = await flow.db.achievement_eval_queue.find_one({"user_id": user_id}, {"_id": 0, "sources": 1}) or {}
    return sorted(entry.get("sources") or [])


async def make_member(flow, user: dict) -> None:
    await flow.db.memberships.insert_one({"user_id": user["id"], "member_status": "active"})


async def connect_dolibarr(flow) -> None:
    await flow.db.settings.update_one({"id": "dolibarr"}, {"$set": {
        "id": "dolibarr", "mode": "live", "environment": "production", "base_url": BASE_URL, "api_key": encrypt_secret(API_KEY),
        "instance": "verein", "entity": 1,
    }}, upsert=True)
    await flow.db.settings.update_one({"id": "dolibarr_sync_state"}, {"$set": {"id": "dolibarr_sync_state", "module_version": "1.9.0"}}, upsert=True)


async def linked(flow, name: str, member_id: int, **fields) -> dict:
    user = await flow.add_user(role="player", name=name)
    if fields:
        await flow.db.users.update_one({"id": user["id"]}, {"$set": fields})
        user.update(fields)
    await flow.db.dolibarr_links.insert_one({"id": f"l-{name}", "user_id": user["id"], "instance": "verein:1", "member_key": f"verein:1:{member_id}",
                                             "member_id": member_id, "member_ref": str(member_id), "status": "verified"})
    return user


# ------------------------------------------------------------------ Katalog


def test_katalog_g_acht_gruppen_mit_stufen_texten_und_zaehlern():
    groups = {g["code"]: g for g in catalog.GROUPS_G}
    assert sorted(groups) == sorted(NEW_GROUPS)
    assert {code for code in groups} <= {g["code"] for g in catalog.ACHIEVEMENT_GROUPS}
    for code, group in groups.items():
        tiers = sorted((t for t in catalog.TIERS_G if t["group_code"] == code), key=lambda t: t["progress_target"])
        assert len(tiers) >= 3, f"{code}: jeder Erfolg hat Stufen"
        assert group["catalog"] == "G" and group["public"] and not group.get("hidden")
        assert group["description"] and group["how_to"] and group["icon"] and group["art"]
        assert all(t["condition_key"] == group["condition_key"] and t["description"] and t["points"] > 0 for t in tiers)
        assert catalog.CONDITION_KEY_STATUS[group["condition_key"]] == "live" and group["condition_key"] in counters.REGISTRY
        assert [t["material"] for t in tiers] == catalog.LADDERS[len(tiers)], code
    # Weibliche Form, wo es sprachlich passt - Sachnamen und neutrale Wörter bleiben ohne.
    assert groups["feedback"]["name_f"] == "Rückmelderin" and groups["first_in_hall"]["name_f"] == "Erste im Saal"
    assert {t["name_f"] for t in catalog.TIERS_G if t["group_code"] == "first_in_hall"} == {"Erste im Saal I", "Erste im Saal II", "Erste im Saal III"}
    assert sorted(code for code, g in groups.items() if not g.get("name_f")) == ["app_streak", "calendar_regular", "honoured", "prize_pickup", "push_pro", "year_review"]
    # Verein nur für Mitglieder; Geehrt und Erste/r im Saal zählen nicht für Kategorie-Meister (role_only).
    assert sorted(code for code, g in groups.items() if g.get("member_only")) == ["first_in_hall", "honoured"]
    assert sorted(code for code, g in groups.items() if g.get("role_only")) == ["first_in_hall", "honoured"]
    texts = {t["code"]: t["description"] for t in catalog.TIERS_G}
    assert texts["feedback_1"] == "1 Rückmeldung gegeben." and texts["feedback_2"] == "5 Rückmeldungen gegeben."
    assert texts["calendar_regular_1"] == "Kalender-Abo an 7 Tagen abgerufen."
    assert texts["app_streak_1"] == "3 Tage in Folge mit der App."
    assert texts["first_in_hall_1"] == "Bei 1 Generalversammlung zuerst eingelassen."


def test_neue_signale_setzt_nur_der_server():
    for name in ("calendar_used", "year_review_opened"):
        assert counters.SIGNAL_RULES[name]["server"] is True


def test_laengste_serie_und_jahr_des_rueckblicks():
    assert counters.longest_run([]) == 0
    assert counters.longest_run(["2026-08-01", "2026-08-02", "2026-08-04", "2026-08-05", "2026-08-06", "kaputt"]) == 3
    assert counters.longest_run(["2026-12-31", "2027-01-01"]) == 2, "über den Jahreswechsel"
    assert counters.review_year("2026-12-20") == 2026 and counters.review_year("2027-01-15") == 2026 and counters.review_year("x") is None


# ------------------------------------------------------------------ Rückmelder


@pytest.mark.asyncio
async def test_rueckmelder_beim_abgeben_einmal_je_turnier(flow, monkeypatch):
    monkeypatch.setattr(feedback, "now_utc", lambda: datetime(2026, 10, 18, 8, 30, tzinfo=timezone.utc))
    cup = await flow.create_tournament(title="Herbst-Cup", status="results_published", start_date="2026-10-17T12:00:00+00:00")
    me = await flow.add_user(role="player", name="Bewerterin")
    other = await flow.add_user(role="player", name="Lieber nicht")
    await flow.register(cup, me, status="checked_in")
    await flow.register(cup, other, status="checked_in")

    flow.act_as(me)
    assert (await flow.post(f"/api/feedback/tournament/{cup['id']}", json={"stars": 5})).status_code == 200
    assert "community" in await queued_sources(flow, me["id"]), "ausgelöst beim Abgeben"
    await drain()
    assert await earned(flow, me["id"], "feedback") == ["feedback_1"]
    # Ein zweites Mal geht nicht - und vergibt nichts doppelt.
    assert (await flow.post(f"/api/feedback/tournament/{cup['id']}", json={"stars": 1})).status_code == 409
    await achievement_queue.request_evaluation([me["id"]], "nochmal", sources={"community"})
    await drain()
    assert await value(me["id"], "feedback_given") == 1
    assert await flow.db.user_achievements.count_documents({"user_id": me["id"], "tier_code": "feedback_1"}) == 1
    # „Lieber nicht“ zählt nicht.
    flow.act_as(other)
    assert (await flow.post(f"/api/feedback/tournament/{cup['id']}/decline")).status_code == 200
    assert await value(other["id"], "feedback_given") == 0


# ------------------------------------------------------------------ Abgeholt


@pytest.mark.asyncio
async def test_abgeholt_beim_abholen_auch_fuer_das_team(flow, mails):
    staff, tournament, team, registration, (lead, member_a, bench), rival_regs = await play.team_cup(
        flow, tournament_fields={"prize_places": [{"group": "overall", "place": 1, "label": "Pokal", "value": "Gutschein"}]})
    await flow.db.tournament_registrations.update_one({"id": registration["id"]}, {"$set": {"lineup": [member_a["id"], bench["id"]]}})
    await play.play_out(flow, staff, tournament, [registration["id"], *[reg["id"] for reg in rival_regs]])
    await play.finish(flow, staff, tournament)
    pickup = await flow.db.prize_pickups.find_one({"tournament_id": tournament["id"]}, {"_id": 0})
    assert pickup["team_id"] == team["id"]
    solo = await flow.add_user(name="Solo")
    own = {"id": new_id(), "source_type": "fastlap", "fastlap_challenge_id": "c1", "user_id": solo["id"], "place": 1,
           "prize_label": "Bestzeit", "status": "ready", "created_at": now_utc().isoformat(), "updated_at": now_utc().isoformat()}
    await flow.db.prize_pickups.insert_one(dict(own))
    await drain()
    assert [await value(person["id"], "prizes_picked_up") for person in (lead, member_a, bench, solo)] == [0, 0, 0, 0], "vorgemerkt ist nicht abgeholt"

    await prize_service.mark_picked_up(pickup["id"], staff["id"])
    await prize_service.mark_picked_up(own["id"], staff["id"])
    assert "tournament" in await queued_sources(flow, member_a["id"]) and "tournament" in await queued_sources(flow, solo["id"])
    await drain()
    assert [await value(person["id"], "prizes_picked_up") for person in (lead, member_a, bench, solo)] == [0, 1, 1, 1], "gespielt haben die Aufgestellten"
    assert [await earned(flow, person["id"], "prize_pickup") for person in (lead, member_a, solo)] == [[], ["prize_pickup_1"], ["prize_pickup_1"]]
    # Noch einmal abgehakt: nichts doppelt.
    await prize_service.mark_picked_up(own["id"], staff["id"])
    await drain()
    assert await value(solo["id"], "prizes_picked_up") == 1
    assert await flow.db.user_achievements.count_documents({"user_id": solo["id"], "tier_code": "prize_pickup_1"}) == 1


# ------------------------------------------------------------------ App-Serie


@pytest.mark.asyncio
async def test_app_serie_zaehlt_tage_in_folge_beim_app_start(flow, still_clock):
    me = await flow.add_user(name="Dauernutzer")
    today = datetime.fromisoformat(triggers._today())
    # Zwei Tage vor heute mit der App, dazwischen keine Lücke - heute macht die Serie voll.
    await flow.db[counters.SIGNALS].insert_one({"user_id": me["id"], "name": "app_open", "count": 2,
                                                "days": {(today - timedelta(days=n)).date().isoformat(): 1 for n in (1, 2)}})
    assert await value(me["id"], "app_streak_max") == 2
    assert await triggers.note_app_day(me["id"]) is True
    assert "signal" in await queued_sources(flow, me["id"])
    await drain()
    assert await value(me["id"], "app_streak_max") == 3
    assert await earned(flow, me["id"], "app_streak") == ["app_streak_1"]
    triggers.reset_memo()
    assert await triggers.note_app_day(me["id"]) is False, "zweimal am selben Tag zählt einmal"
    await drain()
    assert await value(me["id"], "app_streak_max") == 3
    assert await flow.db.user_achievements.count_documents({"user_id": me["id"], "tier_code": "app_streak_1"}) == 1


# ------------------------------------------------------------------ Push-Profi


def push_for(level: str) -> dict:
    return {**notify.level_preferences(level), "push": True}


@pytest.mark.asyncio
async def test_push_profi_beim_speichern_der_benachrichtigungen(flow):
    me = await flow.add_user(name="Pushfan")
    await flow.db.mobile_push_tokens.insert_one({"token": "ExponentPushToken[pushfan]", "user_id": me["id"], "enabled": True})
    # Die Voreinstellung neuer Konten („Alles“) zählt nicht - erst das eigene Speichern.
    await flow.db.users.update_one({"id": me["id"]}, {"$set": {"notification_preferences": push_for("all")}})
    assert await value(me["id"], "push_topics_stage") == 0
    flow.act_as(me)
    assert (await flow.put("/api/users/me", json={"notification_preferences": push_for("few")})).status_code == 200
    assert "profile" in await queued_sources(flow, me["id"])
    await drain()
    assert await earned(flow, me["id"], "push_pro") == ["push_pro_1"]
    assert (await flow.put("/api/users/me", json={"notification_preferences": push_for("all")})).status_code == 200
    await drain()
    assert await earned(flow, me["id"], "push_pro") == ["push_pro_1", "push_pro_2", "push_pro_3"]
    # Nochmal gespeichert: nichts doppelt. Push ganz aus: kein Thema kommt per Push - der Erfolg bleibt.
    assert (await flow.put("/api/users/me", json={"notification_preferences": {**push_for("all"), "push": False, "browser": False}})).status_code == 200
    await drain()
    assert await value(me["id"], "push_topics_stage") == 0
    assert await flow.db.user_achievements.count_documents({"user_id": me["id"], "tier_code": {"$regex": "^push_pro_"}}) == 3


@pytest.mark.asyncio
async def test_push_profi_nur_mit_einem_echten_push_kanal(flow):
    """Review #2691, Punkt 7: Schalter allein reichen nicht - es braucht ein Gerät mit Push oder einen angemeldeten Browser.
    Die Voreinstellung einmal unverändert zu speichern reicht dagegen."""
    me = await flow.add_user(name="Ohne Geraet")
    saved = {"notification_preferences": push_for("all"), "notification_prefs_saved_at": now_utc().isoformat()}
    await flow.db.users.update_one({"id": me["id"]}, {"$set": saved})
    assert await value(me["id"], "push_topics_stage") == 0, "kein Gerät, kein Browser"
    await flow.db.mobile_push_tokens.insert_one({"token": "ExponentPushToken[aus]", "user_id": me["id"], "enabled": False})
    assert await value(me["id"], "push_topics_stage") == 0, "ein abgemeldetes Gerät ist kein Push"
    await flow.db.web_push_subscriptions.insert_one({"id": new_id(), "user_id": me["id"], "endpoint_hash": "h-browser"})
    assert await value(me["id"], "push_topics_stage") == 3, "ein angemeldeter Browser ist ein Push-Kanal"
    # Browser-Kanal aus, App-Kanal an, aber kein Gerät: wieder nichts.
    await flow.db.users.update_one({"id": me["id"]}, {"$set": {"notification_preferences": {**push_for("all"), "browser": False}}})
    assert await value(me["id"], "push_topics_stage") == 0
    await flow.db.mobile_push_tokens.insert_one({"token": "ExponentPushToken[an]", "user_id": me["id"], "enabled": True})
    assert await value(me["id"], "push_topics_stage") == 3


# ------------------------------------------------------------------ Geehrt


@pytest.mark.asyncio
async def test_geehrt_beim_lesen_der_ehrungen_und_beim_taeglichen_abgleich(flow, fake):
    await connect_dolibarr(flow)
    fake.add(member(12))
    fake.add_honour(12, kind="honorary", kind_label="Ehrenmitgliedschaft", title="Ehrenmitglied", given_on="2026-05-01")
    fake.add_honour(12, kind="merit", kind_label="Verdienstnadel", title="Verdienstnadel in Silber", given_on="2026-03-14", publishable=False)
    paula = await linked(flow, "paula", 12)
    await make_member(flow, paula)
    flow.act_as(paula)
    assert (await flow.get("/api/me/honours")).json()["available"] is True
    assert await value(paula["id"], "honours_received") == 1, "nur die freigegebene"
    assert "club" in await queued_sources(flow, paula["id"])
    await drain()
    assert await earned(flow, paula["id"], "honoured") == ["honoured_1"]
    # Noch einmal gelesen: nichts Neues, nichts doppelt.
    assert (await flow.get("/api/me/honours")).status_code == 200
    assert await flow.db.achievement_eval_queue.find_one({"user_id": paula["id"]}) is None
    # Der Vorstand ehrt noch einmal: Der tägliche Abgleich liest es mit.
    fake.add_honour(12, kind="jubilee", kind_label="Jubiläum", title="5 Jahre", given_on="2026-11-01")
    await flow.db.user_achievement_stats.update_one({"user_id": paula["id"]}, {"$set": {"club.shifts_at": "2000-01-01T00:00:00+00:00"}})
    assert (await member_activity.refresh_due(flow.db))["refreshed"] == 1
    assert await value(paula["id"], "honours_received") == 2
    await drain()
    assert await earned(flow, paula["id"], "honoured") == ["honoured_1", "honoured_2"]
    record = (await flow.db.user_achievement_stats.find_one({"user_id": paula["id"]}, {"_id": 0, "club": 1}))["club"]
    assert record["honours"] == 2 and "honours_at" in record, "nur die Zahl, keine Art und kein Titel"


@pytest.mark.asyncio
async def test_geehrt_das_erste_lesen_kommt_im_nachtrag_still(flow):
    """Review #2691, Punkt 3: Der Abgleich liest die alten Ehrungen erst nach und nach - das erste Lesen meldet im Nachtrag
    nichts laut. Spätere neue Ehrungen melden sich wie immer."""
    paula = await flow.add_user(role="player", name="Paula")
    await make_member(flow, paula)
    assert (await recount.begin_backfill(flow.db, marker=MARKER)).startswith("silent backfill on")
    await achievement_queue.sweep(everyone=True)
    await drain()
    assert await member_activity.note_honours(flow.db, paula["id"], 1) is True
    assert (await flow.db.achievement_eval_queue.find_one({"user_id": paula["id"]}, {"_id": 0})).get("announce") is None
    await drain()
    award = await flow.db.user_achievements.find_one({"user_id": paula["id"], "tier_code": "honoured_1"}, {"_id": 0})
    assert award and award.get("recount") is True
    assert await flow.db.notifications.count_documents({"user_id": paula["id"], "kind": "achievement"}) == 0
    # Die zweite Ehrung (schon gelesen worden): ein echtes Ereignis, laut vorgemerkt.
    assert await member_activity.note_honours(flow.db, paula["id"], 2) is True
    assert (await flow.db.achievement_eval_queue.find_one({"user_id": paula["id"]}, {"_id": 0}))["announce"] == ["club"]


def test_geehrt_ohne_merker_ist_nicht_freigegeben():
    """Review #2691, Punkt 5: Zähler und Anzeige werten eine Ehrung ohne ``publishable`` gleich - als nicht freigegeben."""
    from services import dolibarr_honours

    rows = [{"kind": "honorary", "title": "Ehrenmitglied"}, {"kind": "merit", "title": "Nadel", "publishable": True},
            {"kind": "jubilee", "title": "5 Jahre", "publishable": False}]
    assert member_activity.honour_count(rows) == 1
    assert [dolibarr_honours.honour_view(row)["publishable"] for row in rows] == [False, True, False]


# ------------------------------------------------------------------ Öffentliche Ausgaben ohne Vereins-Erfolge


@pytest.mark.asyncio
async def test_vereins_erfolge_nie_in_laufband_erfolg_der_woche_bestenliste_und_spielerliste(flow):
    """Review #2691, Punkt 1: Geehrt und Erste/r im Saal (und alle Vereins-Erfolge) sind vereinsintern - nie im Laufband,
    nie Erfolg der Woche (auch Discord), nicht in der öffentlichen Bestenliste und nicht als Top-Erfolg in der Spielerliste."""
    from services import achievement_visibility as visibility

    paula = await flow.add_user(role="player", name="Paula")
    await make_member(flow, paula)
    await flow.db.users.update_one({"id": paula["id"]}, {"$set": {"privacy_public_profile": True}})
    end = visibility.week_window()[1]
    when = (end - timedelta(days=2)).astimezone(timezone.utc).isoformat()
    for code in ("first_in_hall_3", "honoured_3", "membership_tenure_1"):
        await flow.db.user_achievements.insert_one({"id": new_id(), "user_id": paula["id"], "tier_code": code, "group_code": code.rsplit("_", 1)[0],
                                                    "level": 4, "earned_at": when})
    flow.act_as(None)
    overview = (await flow.get("/api/achievements/overview")).json()
    club = {"first_in_hall_3", "honoured_3", "membership_tenure_1"}
    assert not club & {row["tier_code"] for row in overview.get("recent") or []}
    assert ((visibility.without_secret_week(await visibility.achievement_of_week(flow.db, force=True), set(), set()) or {}).get("award") or {}).get("tier_code") not in club
    # Eine Rangliste nur aus Vereins-Erfolgen gibt es öffentlich nicht; in der Gesamtzahl zählen sie mit (Review N1).
    assert (await flow.get("/api/achievements/leaderboard?category=club")).json() == []
    assert any(row.get("user_id") == paula["id"] for row in await visibility.leaderboard(flow.db))
    listed = (await flow.get("/api/users/public-list")).json()
    rows = listed["items"] if isinstance(listed, dict) else listed
    mine = next(row for row in rows if row["id"] == paula["id"])
    assert (mine.get("top_achievement") or {}).get("code") not in club
    # Die Person selbst sieht ihren Top-Erfolg weiter.
    flow.act_as(paula)
    listed = (await flow.get("/api/users/public-list")).json()
    rows = listed["items"] if isinstance(listed, dict) else listed
    assert (next(row for row in rows if row["id"] == paula["id"]).get("top_achievement") or {}).get("code") in club


# ------------------------------------------------------------------ Rückmelder: zwei Abgaben zugleich


@pytest.mark.asyncio
async def test_rueckmelder_zwei_abgaben_zugleich_zaehlen_einmal(flow, monkeypatch):
    """Review #2691, Punkt 2: Zählt je Turnier bzw. Event - auch wenn zwei Abgaben zugleich zwei Quittungen hinterlassen."""
    from flow_harness import InterleavedReads

    monkeypatch.setattr(feedback, "now_utc", lambda: datetime(2026, 10, 18, 8, 30, tzinfo=timezone.utc))
    cup = await flow.create_tournament(title="Herbst-Cup", status="results_published", start_date="2026-10-17T12:00:00+00:00")
    me = await flow.add_user(role="player", name="Doppelt")
    await flow.register(cup, me, status="checked_in")
    gate = InterleavedReads(flow.db, "feedback_receipts", parties=2)
    await asyncio.gather(*(feedback.submit(gate, me, "tournament", cup["id"], stars=5, tags=[], text="") for _ in range(2)),
                         return_exceptions=True)
    assert await value(me["id"], "feedback_given") == 1


# ------------------------------------------------------------------ Datensparsamkeit und Motiv


@pytest.mark.asyncio
async def test_kalender_und_rueckblick_speichern_nur_den_tag(flow, still_clock):
    """Review #2691, Punkt 6: Für Kalender-Abruf und Rückblick reicht der Tag - auch ``first_at`` und ``last_at`` ohne Uhrzeit."""
    me = await flow.add_user(name="Sparsam")
    assert await triggers.note_calendar_day(me["id"]) is True
    assert await triggers.note_year_review(me["id"]) is True
    for name in ("calendar_used", "year_review_opened"):
        doc = await flow.db[counters.SIGNALS].find_one({"user_id": me["id"], "name": name}, {"_id": 0})
        assert doc["first_at"] == doc["last_at"] == triggers._today() and len(doc["last_at"]) == 10, name


def test_rueckblick_motiv_pfeilspitze_am_ende_des_bogens():
    """Review #2691, Punkt 8: Die Spitze des Pfeils sitzt am Ende des Bogens, nicht daneben."""
    import re

    text = (pathlib.Path(__file__).resolve().parents[2] / "frontend" / "src" / "components" / "achievements" / "motifs" / "people.jsx").read_text(encoding="utf-8")
    block = text.split('"year-review": (', 1)[1].split("),", 1)[0]
    arc_end = [float(v) for v in re.search(r'd="M[\d. ]+A[\d. ]+? ([\d.]+) ([\d.]+)"', block).groups()]
    head = re.search(r'd="M([\d.]+) ([\d.]+) V([\d.]+) H([\d.]+)"', block).groups()
    corner = (float(head[0]), float(head[2]))
    assert abs(corner[0] - arc_end[0]) <= 2 and abs(corner[1] - arc_end[1]) <= 2, (corner, arc_end)


# ------------------------------------------------------------------ Erste/r im Saal


async def assembly(flow, fake) -> dict:
    """GV heute: Otto (Obmann, 7) lässt ein; Paula (12) mit Konto und Karte; Dora (14) ohne Konto."""
    await connect_dolibarr(flow)
    for member_id, firstname in ((7, "Otto"), (12, "Paula"), (14, "Dora")):
        fake.add(member(member_id, firstname=firstname))
    fake.board_today = {7}
    fake.add_meeting(GV, day=fake.today, invited=[(7, True), (12, True), (14, True)])
    otto = await linked(flow, "otto", 7, areas=["club"])
    paula = await linked(flow, "paula", 12)
    await flow.db.memberships.insert_one({"user_id": paula["id"], "member_status": "active", "first_name": "Paula", "last_name": "Beispiel"})
    return {"otto": otto, "paula": paula}


async def card_code(flow, user: dict) -> str:
    flow.act_as(user)
    card = await flow.get("/api/account/member-card")
    assert card.status_code == 200 and card.json()["status"] == "valid", card.text
    return card.json()["verify_url"]


async def settle(flow) -> None:
    """Alle Einlässe sind seit zehn Minuten gültig."""
    earlier = (now_utc() - timedelta(minutes=10)).isoformat()
    await flow.db.meeting_admissions.update_many({"state": "present"}, {"$set": {"admitted_at": earlier, "updated_at": earlier}})


async def flagged(flow, meeting_id: int = GV) -> list[int]:
    return sorted(row["member_id"] for row in await flow.db.meeting_admissions.find({"meeting_id": meeting_id, "first": True}, {"_id": 0, "member_id": 1}).to_list(10))


@pytest.mark.asyncio
async def test_erste_im_saal_beim_einlass_genau_eine_person(flow, fake):
    people = await assembly(flow, fake)
    code = await card_code(flow, people["paula"])
    flow.act_as(people["otto"])
    assert (await flow.post(f"/api/admin/admission/{GV}/scan", json={"code": code})).status_code == 200
    assert (await flow.post(f"/api/admin/admission/{GV}/scan", json={"number": "14"})).status_code == 200
    assert await flagged(flow) == [12], "Paula kam zuerst"
    first = await flow.db.meeting_admissions.find_one({"meeting_id": GV, "member_id": 12}, {"_id": 0})
    # Ausgewertet wird (noch einmal), wenn der Einlass zählt. Das Öffnen der Karte davor wartet nicht darauf.
    entry = await flow.db.achievement_eval_queue.find_one({"user_id": people["paula"]["id"]}, {"_id": 0})
    assert entry and "club" in entry["sources"] and entry["again_at"] > (now_utc() + timedelta(minutes=5)).isoformat()
    assert entry["due_at"] <= now_utc().isoformat(), "die Karte ist schon dran"
    assert await value(people["paula"]["id"], "meetings_first_admitted") == 0, "ganz frische Einlässe zählen noch nicht"
    await achievement_queue.process_queue()
    later = await flow.db.achievement_eval_queue.find_one({"user_id": people["paula"]["id"]}, {"_id": 0})
    assert later and later["again_at"] > (now_utc() + timedelta(minutes=5)).isoformat(), "die späte Auswertung steht danach noch an"
    # Dieselbe Karte noch einmal: kein neuer Einlass, die Erste bleibt Paula.
    code = await card_code(flow, people["paula"])
    flow.act_as(people["otto"])
    assert (await flow.post(f"/api/admin/admission/{GV}/scan", json={"code": code})).json()["already"] is True
    again = await flow.db.meeting_admissions.find_one({"meeting_id": GV, "member_id": 12}, {"_id": 0})
    assert again["admitted_at"] == first["admitted_at"] and await flagged(flow) == [12]

    await settle(flow)
    assert await value(people["paula"]["id"], "meetings_first_admitted") == 1
    assert await value(people["otto"]["id"], "meetings_first_admitted") == 0
    await badges.evaluate_user_progress(people["paula"]["id"], {"club"})
    await badges.evaluate_user_progress(people["paula"]["id"], {"club"})
    assert await earned(flow, people["paula"]["id"], "first_in_hall") == ["first_in_hall_1"]
    assert await flow.db.user_achievements.count_documents({"user_id": people["paula"]["id"], "tier_code": "first_in_hall_1"}) == 1
    export = await dolibarr_admission.first_meetings(flow.db, people["paula"]["id"], 12)
    assert export == {GV}


@pytest.mark.asyncio
async def test_ruecknahme_gleich_danach_gibt_den_platz_weiter_spaeter_nicht(flow, fake):
    people = await assembly(flow, fake)
    code = await card_code(flow, people["paula"])
    flow.act_as(people["otto"])
    await flow.post(f"/api/admin/admission/{GV}/scan", json={"code": code})
    await flow.post(f"/api/admin/admission/{GV}/scan", json={"number": "14"})
    assert await flagged(flow) == [12]
    # Gleich zurückgenommen (falscher Ausweis): Der Platz geht an Dora.
    assert (await flow.post(f"/api/admin/admission/{GV}/undo", json={"member_id": 12, "reason": "falscher Ausweis"})).status_code == 200
    assert await flagged(flow) == [14]
    # Paula kommt wieder - sie ist jetzt nicht mehr die Erste.
    code = await card_code(flow, people["paula"])
    flow.act_as(people["otto"])
    assert (await flow.post(f"/api/admin/admission/{GV}/scan", json={"code": code})).status_code == 200
    await settle(flow)
    assert await flagged(flow) == [14] and await value(people["paula"]["id"], "meetings_first_admitted") == 0


@pytest.mark.asyncio
async def test_ruecknahme_nach_dem_erfolg_behaelt_den_merker_und_die_wiederkehr_zaehlt_nicht(flow, fake):
    """Review #2691, Punkt 4: Hat der Merker schon einen Erfolg gebracht, bleibt er an der zurückgenommenen Runde - niemand
    wird zweite Erste, und wer wiederkommt, ist nicht wieder Erste. Ohne Erfolg geht er weiter, auch nach fünf Minuten."""
    people = await assembly(flow, fake)
    paula = people["paula"]
    code = await card_code(flow, paula)
    flow.act_as(people["otto"])
    await flow.post(f"/api/admin/admission/{GV}/scan", json={"code": code})
    await flow.post(f"/api/admin/admission/{GV}/scan", json={"number": "14"})
    await settle(flow)
    await badges.evaluate_user_progress(paula["id"], {"club"})
    assert await earned(flow, paula["id"], "first_in_hall") == ["first_in_hall_1"]
    flow.act_as(people["otto"])
    assert (await flow.post(f"/api/admin/admission/{GV}/undo", json={"member_id": 12, "reason": "ging wieder"})).status_code == 200
    assert await flagged(flow) == [12], "der Erfolg ist vergeben - kein zweiter Erster"
    code = await card_code(flow, paula)
    flow.act_as(people["otto"])
    assert (await flow.post(f"/api/admin/admission/{GV}/scan", json={"code": code})).status_code == 200
    await settle(flow)
    assert await value(paula["id"], "meetings_first_admitted") == 0, "nach der Wiederkehr nicht wieder Erste"
    assert await dolibarr_admission.first_meetings(flow.db, "niemand", 14) == set()


@pytest.mark.asyncio
async def test_ruecknahme_nach_fuenf_minuten_ohne_erfolg_gibt_den_platz_weiter(flow, fake):
    """Die Lücke zwischen „zählt“ (5 Minuten) und der späten Auswertung: Ohne vergebenen Erfolg wandert der Merker weiter."""
    people = await assembly(flow, fake)
    code = await card_code(flow, people["paula"])
    flow.act_as(people["otto"])
    await flow.post(f"/api/admin/admission/{GV}/scan", json={"code": code})
    await flow.post(f"/api/admin/admission/{GV}/scan", json={"number": "14"})
    await settle(flow)
    assert (await flow.post(f"/api/admin/admission/{GV}/undo", json={"member_id": 12, "reason": "falscher Ausweis"})).status_code == 200
    assert await flagged(flow) == [14]
    assert await value(people["paula"]["id"], "meetings_first_admitted") == 0


@pytest.mark.asyncio
async def test_versammlung_von_vorher_nur_mit_stabiler_ankunft(flow):
    """Nachtrag alter Versammlungen (ohne Merker): die früheste Ankunft laut Vereinsmodul. Ohne Ankunft oder bei
    Gleichstand niemand - ein zweiter Scan (``updated_at``) entscheidet nie."""
    paula = await flow.add_user(name="Paula")
    old = "2026-03-14T17:55:00+00:00"
    later_scan = "2026-03-14T18:30:00+00:00"
    await flow.db.meeting_admissions.insert_many([
        # Versammlung 1: Paula kam um 18:50, die andere um 18:55 - Paula wurde später noch einmal gescannt.
        {"meeting_id": 1, "member_id": 40, "user_id": paula["id"], "state": "present", "arrived": "18:50", "updated_at": later_scan},
        {"meeting_id": 1, "member_id": 41, "user_id": None, "state": "present", "arrived": "18:55", "updated_at": old},
        # Versammlung 2: eine Ankunft fehlt - die Reihenfolge ist nicht sicher.
        {"meeting_id": 2, "member_id": 40, "user_id": paula["id"], "state": "present", "arrived": "", "updated_at": "2026-03-14T17:00:00+00:00"},
        {"meeting_id": 2, "member_id": 41, "user_id": None, "state": "present", "arrived": "18:55", "updated_at": old},
        # Versammlung 3: Gleichstand in der Minute.
        {"meeting_id": 3, "member_id": 40, "user_id": paula["id"], "state": "present", "arrived": "18:50", "updated_at": old},
        {"meeting_id": 3, "member_id": 41, "user_id": None, "state": "present", "arrived": "18:50", "updated_at": old},
    ])
    assert await dolibarr_admission.first_meetings(flow.db, paula["id"], 40) == {1}
    assert await dolibarr_admission.first_meetings(flow.db, "niemand", 41) == set()


@pytest.mark.asyncio
async def test_zwei_einlaesse_zugleich_ergeben_nie_zwei_erste(flow, monkeypatch):
    stamp = now_utc().isoformat()
    await flow.db.meeting_admissions.insert_many([
        {"meeting_id": 9, "member_id": member_id, "state": "present", "arrived": "18:58", "admitted_at": stamp, "updated_at": stamp}
        for member_id in (31, 32, 33)])
    results = await asyncio.gather(*(dolibarr_admission.claim_first(flow.db, 9) for _ in range(6)))
    assert [r for r in results if r] == [31] and await flagged(flow, 9) == [31], "Gleichstand: die kleinere Mitgliedsnummer"
    assert await dolibarr_admission.claim_first(flow.db, 9) is None
    if not flow.real_mongo:
        return  # den eindeutigen Teil-Index kennt nur ein echter Server (FLOW_MONGO_URL)
    # Die Datenbank selbst lässt keinen zweiten Merker zu.
    with pytest.raises(DuplicateKeyError):
        await flow.db.meeting_admissions.update_one({"meeting_id": 9, "member_id": 32}, {"$set": {"first": True}})
    # Zwei Scans zugleich, die verschiedene Erste sähen (beide lesen „noch keiner“): nur einer setzt sich durch.
    await flow.db.meeting_admissions.update_many({"meeting_id": 9}, {"$unset": {"first": ""}})
    picks = iter([{"member_id": 32}, {"member_id": 33}])

    async def earliest(_db, _meeting_id):
        await asyncio.sleep(0)
        return next(picks)

    monkeypatch.setattr(dolibarr_admission, "earliest_present", earliest)
    results = await asyncio.gather(dolibarr_admission.claim_first(flow.db, 9), dolibarr_admission.claim_first(flow.db, 9))
    assert len([r for r in results if r]) == 1 and len(await flagged(flow, 9)) == 1


# ------------------------------------------------------------------ Kalender-Stammgast


@pytest.mark.asyncio
async def test_kalender_stammgast_zaehlt_je_tag_einmal(flow, still_clock):
    me = await flow.add_user(name="Planer")
    flow.act_as(me)
    path = (await flow.post("/api/calendar/personal")).json()["path"]
    today = datetime.fromisoformat(triggers._today())
    # Sechs Tage hat der Kalender schon abgerufen - heute ist der siebte.
    await flow.db[counters.SIGNALS].insert_one({"user_id": me["id"], "name": "calendar_used", "count": 6,
                                                "days": {(today - timedelta(days=n)).date().isoformat(): 1 for n in range(1, 7)}})
    flow.act_as(None)
    for _ in range(3):
        assert (await flow.get(path)).status_code == 200
    doc = await flow.db[counters.SIGNALS].find_one({"user_id": me["id"], "name": "calendar_used"}, {"_id": 0})
    assert len(doc["days"]) == 7 and doc["count"] == 7, "drei Abrufe am selben Tag zählen einmal"
    assert set(doc) == {"user_id", "name", "count", "days", "last_at"}, "nur der Tag - keine Adresse, kein Programm"
    await drain()
    assert await value(me["id"], "calendar_feed_days") == 7 and await value(me["id"], "calendar_subscribed") == 1
    assert await earned(flow, me["id"], "calendar_regular") == ["calendar_regular_1"]
    triggers.reset_memo()
    assert (await flow.get(path)).status_code == 200
    await drain()
    assert await flow.db.user_achievements.count_documents({"user_id": me["id"], "tier_code": "calendar_regular_1"}) == 1


# ------------------------------------------------------------------ Rückblick


@pytest.mark.asyncio
async def test_rueckblick_beim_oeffnen_im_zeitraum(flow, monkeypatch):
    me = await flow.add_user(name="Rueckblickerin")
    window = {"year": 2026}

    async def review(_db, user, year):
        return {"year": year, "user_id": user["id"]}

    monkeypatch.setattr(year_review, "window_year", lambda *_args, **_kwargs: window["year"])
    monkeypatch.setattr(year_review, "build_review", review)
    monkeypatch.setattr(year_review, "summary_rows", lambda _review: [])
    flow.act_as(me)
    assert (await flow.get("/api/year-review/me")).status_code == 200
    assert "signal" in await queued_sources(flow, me["id"])
    await drain()
    assert await value(me["id"], "year_reviews_opened") == 1
    assert await earned(flow, me["id"], "year_review") == ["year_review_1"]
    assert (await flow.get("/api/year-review/me")).status_code == 200
    await drain()
    assert await value(me["id"], "year_reviews_opened") == 1, "am selben Tag und im selben Jahr einmal"
    assert await flow.db.user_achievements.count_documents({"user_id": me["id"], "tier_code": "year_review_1"}) == 1
    # Außerhalb des Zeitraums (Vorschau der Redaktion) zählt nichts.
    other = await flow.add_user(name="Vorschau")
    window["year"] = None
    flow.act_as(other)
    await flow.get("/api/year-review/me?vorschau=true")
    assert await flow.db[counters.SIGNALS].find_one({"user_id": other["id"], "name": "year_review_opened"}) is None
    # Ein Client kann das Signal nicht selbst melden.
    assert (await flow.post("/api/achievements/signal", json={"name": "year_review_opened"})).json() == {"accepted": False, "reason": "unknown"}


# ------------------------------------------------------------------ Nachtrag


async def with_history(flow, name: str) -> dict:
    """Ein Mitglied, dem einiges schon zusteht: Bewertung abgegeben, Gewinn abgeholt, drei App-Tage in Folge, Push für alle
    Themen gespeichert, eine freigegebene Ehrung, als Erste bei einer früheren Versammlung eingelassen, Kalender-Link
    zuletzt abgerufen."""
    user = await flow.add_user(name=name)
    await make_member(flow, user)
    uid = user["id"]
    old = "2026-03-14T17:55:00+00:00"
    await flow.db.feedback_receipts.insert_many([
        {"id": new_id(), "user_id": uid, "kind": "event", "target_id": "e1", "status": "answered", "day": "2026-05-02"},
        {"id": new_id(), "user_id": uid, "kind": "event", "target_id": "e2", "status": "declined", "day": "2026-06-02"},
    ])
    await flow.db.prize_pickups.insert_one({"id": new_id(), "source_type": "fastlap", "user_id": uid, "place": 1, "status": "picked_up",
                                            "created_at": old, "updated_at": old})
    first = datetime(2026, 8, 1, 10, 0, tzinfo=timezone.utc)
    await flow.db.refresh_tokens.insert_many([
        {"id": f"rt-{uid}-{i}", "jti": f"j-{uid}-{i}", "user_id": uid, "client": "mobile", "created_at": first + timedelta(days=i),
         "expires_at": now_utc() + timedelta(days=90)} for i in range(3)])
    await flow.db.users.update_one({"id": uid}, {"$set": {"notification_preferences": push_for("all"), "notification_prefs_saved_at": old}})
    await flow.db.mobile_push_tokens.insert_one({"token": f"ExponentPushToken[{uid}]", "user_id": uid, "enabled": True})
    await flow.db.dolibarr_honours.insert_one({"user_id": uid, "public": True, "items": [{"kind": "honorary", "title": "Ehrenmitglied"}]})
    await flow.db.meeting_admissions.insert_many([
        {"meeting_id": 3, "member_id": 40, "user_id": uid, "state": "present", "arrived": "18:50", "updated_at": old},
        {"meeting_id": 3, "member_id": 41, "user_id": None, "state": "present", "arrived": "18:55", "updated_at": "2026-03-14T17:50:00+00:00"},
    ])
    await flow.db.calendar_feed_tokens.insert_one({"user_id": uid, "token_hash": f"h-{uid}", "created_at": now_utc(), "last_used_at": now_utc()})
    return user


@pytest.mark.asyncio
async def test_nachtrag_holt_die_neuen_erfolge_still_nach(flow):
    paula = await with_history(flow, "Paula")
    assert (await recount.begin_backfill(flow.db, marker=MARKER)).startswith("silent backfill on")
    await achievement_queue.sweep(everyone=True)
    await drain()
    got = {a["tier_code"]: a async for a in flow.db.user_achievements.find({"user_id": paula["id"]}, {"_id": 0})}
    wanted = {"feedback_1", "prize_pickup_1", "app_streak_1", "push_pro_1", "push_pro_2", "push_pro_3", "honoured_1", "first_in_hall_1"}
    assert wanted <= set(got), sorted(wanted - set(got))
    assert all(got[code].get("recount") is True and got[code].get("recount_id") == MARKER for code in wanted)
    # Früheste Ankunft entscheidet bei Versammlungen von vorher - die andere Person (18:55) ist nicht Erste.
    assert await value(paula["id"], "meetings_first_admitted") == 1
    # Kalender-Tage und geöffnete Rückblicke gab es vorher nicht: ein Tag bzw. nichts - kein Erfolg.
    assert await value(paula["id"], "calendar_feed_days") == 1 and await value(paula["id"], "year_reviews_opened") == 0
    assert not {code for code in got if code.startswith(("calendar_regular_", "year_review_"))}
    # Still: keine Einzel-Meldung; am Ende eine Glocke ohne Push.
    assert await flow.db.achievement_outbox.count_documents({"user_id": paula["id"]}) == 0
    assert await flow.db.notifications.count_documents({"user_id": paula["id"], "kind": {"$in": ["achievement", "level"]}}) == 0
    assert (await recount.finish(flow.db))["status"] == "done"
    bells = await flow.db.notifications.find({"user_id": paula["id"], "kind": recount.NOTIFY_KIND}, {"_id": 0}).to_list(10)
    assert len(bells) == 1 and bells[0]["meta"]["no_push"] is True
    # Ein zweiter Nachtrag mit derselben Kennung tut nichts.
    assert await recount.begin_backfill(flow.db, marker=MARKER) == "already present"
