"""Wofür es einen Erfolg gab (#2740) - gespeichert bei der Vergabe, ausgeliefert nur in den eigenen Ansichten.

Je Vergabe-Art: Zähler nach einem bestätigten Ergebnis (mit dem Turnier, über die Warteschlange), Platzierung beim
Turnierabschluss, Verwaltung (Einzelvergabe ohne, Vorfall mit Notiz für die Person) und alte Vergaben ohne Grund. Der Name
des Turniers bleibt der zum Zeitpunkt der Vergabe. ``reason_text`` gibt es unter ``/achievements/me`` und in der Zeremonie
(``/me/ceremony``) - nie auf fremden Profilen, im Katalog, beim Teilen oder in der Übersicht.
"""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402

import badges  # noqa: E402
from models import new_id, now_utc  # noqa: E402
from services import achievement_ceremony, achievement_counters, achievement_queue  # noqa: E402
from services import achievement_reason as reason  # noqa: E402
from services import achievement_visibility as visibility  # noqa: E402
from services.match_notifications import notify_match_result_confirmed  # noqa: E402

LOOK = {"icon": "trophy", "accent_color": "#23AAE1"}
GROUPS = [
    {"code": "lob", "id": "lob", "name": "Fairplay", "category": "match", "public": True, "is_negative": False, "sort_order": 1, **LOOK},
    {"code": "leser", "id": "leser", "name": "Leseratte", "category": "community", "public": True, "is_negative": False, "sort_order": 2, **LOOK},
    {"code": "sieger", "id": "sieger", "name": "Champion", "category": "tournament", "public": True, "is_negative": False, "sort_order": 3, **LOOK},
    {"code": "spielmacher", "id": "spielmacher", "name": "Spielmacher", "category": "match", "public": True, "is_negative": False, "sort_order": 4, **LOOK},
    {"code": "ehre", "id": "ehre", "name": "Ehrenlöwe", "category": "special", "public": True, "is_negative": False, "sort_order": 5, **LOOK},
    {"code": "neg_holz", "id": "neg_holz", "name": "Holzmedaille", "category": "fun", "public": False, "is_negative": True, "sort_order": 6, **LOOK},
    {"code": "neg_streit", "id": "neg_streit", "name": "Streithahn", "category": "fun", "public": False, "is_negative": True, "sort_order": 7, **LOOK},
]
TIERS = [
    {"code": "lob_1", "group_code": "lob", "name": "Fairplay I", "condition_key": "commendations_given", "progress_target": 1, "description": "1-mal GG gegeben."},
    {"code": "leser_1", "group_code": "leser", "name": "Leseratte I", "condition_key": "news_read", "progress_target": 1, "description": "1 News gelesen."},
    {"code": "sieger_1", "group_code": "sieger", "name": "Champion I", "condition_key": "tournaments_won", "progress_target": 1, "description": "1 Turnier gewonnen."},
    {"code": "spielmacher_5", "group_code": "spielmacher", "name": "Spielmacher V", "condition_key": "matches_played", "progress_target": 500, "description": "500 Matches gespielt."},
    {"code": "ehre_1", "group_code": "ehre", "name": "Ehrenlöwe", "manual_only": True, "description": "Für besondere Verdienste.", "material": "legendary", "rank": 8, "level": 5},
    {"code": "neg_holzmedaille", "group_code": "neg_holz", "name": "Holzmedaille", "description": "Platz 4. Knapp daneben."},
    {"code": "neg_dispute", "group_code": "neg_streit", "name": "Streithahn", "manual_only": True, "description": "Dispute eröffnet."},
]
LEVEL = {"level": 3, "title": "Welpe", "prestige": 0}


@pytest_asyncio.fixture
async def flow(monkeypatch):
    instance, shutdown = make_flow()
    monkeypatch.setattr(achievement_queue, "EVAL_DELAY_SECONDS", -1)
    monkeypatch.setattr(achievement_queue, "BUNDLE_WINDOW_SECONDS", -1)

    async def current_level(db, user_id):
        return dict(LEVEL)

    monkeypatch.setattr(achievement_ceremony, "_current_level", current_level)
    try:
        await instance.db.achievement_groups.insert_many([dict(g) for g in GROUPS])
        await instance.db.achievements.insert_many([{"id": t["code"], "points": 10, "material": "wood", "rank": 1, "level": 1, **t} for t in TIERS])
        visibility.reset_rarity_cache()
        yield instance
    finally:
        visibility.reset_rarity_cache()
        await shutdown()


async def drain():
    for _ in range(6):
        if not (await achievement_queue.process_queue())["evaluated"]:
            break


async def award_of(flow, user, code) -> dict | None:
    return await flow.db.user_achievements.find_one({"user_id": user["id"], "tier_code": code}, {"_id": 0})


async def mine(flow, user) -> dict:
    flow.act_as(user)
    res = await flow.get("/api/achievements/me")
    assert res.status_code == 200, res.text
    return res.json()


def tier_texts(data: dict) -> dict:
    """``reason_text`` je erhaltener Stufe im Katalog - und dieselbe in der Liste der Vergaben."""
    tiers = {t["code"]: t.get("reason_text") for g in data["groups"] for t in g["tiers"] if t["earned"]}
    awards = {a["code"]: a.get("reason_text") for a in data["awards"]}
    assert tiers == awards
    return tiers


async def solo_match(flow, tournament, *people) -> dict:
    regs = [await flow.register(tournament, person) for person in people]
    match = {"id": new_id(), "tournament_id": tournament["id"], "stage_id": new_id(), "match_key": "A", "match_type": "duel",
             "status": "completed", "completed_at": "2026-11-28T22:41:00+00:00", "updated_at": now_utc().isoformat(),
             "slots": [{"slot": n + 1, "position": n + 1, "status": "filled", "registration_id": reg["id"]} for n, reg in enumerate(regs)],
             "results": [{"registration_id": regs[0]["id"], "rank": 1, "score": 2, "outcome": "winner"},
                         {"registration_id": regs[1]["id"], "rank": 2, "score": 0}]}
    await flow.db.matches_v2.insert_one(dict(match))
    return match


# ------------------------------------------------------------------ Kein Anlass bei Nachträgen

@pytest.mark.asyncio
async def test_no_occasion_for_recount_recheck_and_corrections(flow, monkeypatch):
    from routes.tournament_lifecycle_routes import _request_finish_evaluation
    from services import achievement_recount as recount

    paula, max_ = await flow.add_user(name="paula"), await flow.add_user(name="max")
    tournament = await flow.create_tournament(title="Alter Cup 2025", status="results_published")
    match = await solo_match(flow, tournament, paula, max_)

    # Abschluss nachholen: kein „zuletzt“ - es ist ein Nachtrag, kein Ereignis.
    await _request_finish_evaluation(flow.db, tournament["id"], "recheck")
    assert "occasions" not in await flow.db.achievement_eval_queue.find_one({"user_id": paula["id"]}, {"_id": 0})
    await flow.db.achievement_eval_queue.delete_many({})
    # Ergebnis korrigiert (force): ebenso.
    await notify_match_result_confirmed(flow.db, match, force=True)
    assert "occasions" not in await flow.db.achievement_eval_queue.find_one({"user_id": paula["id"]}, {"_id": 0})
    await flow.db.achievement_eval_queue.delete_many({})
    # Veröffentlichen (kein Nachtrag) nennt das Turnier weiter.
    await _request_finish_evaluation(flow.db, tournament["id"], "results_published")
    assert (await flow.db.achievement_eval_queue.find_one({"user_id": paula["id"]}, {"_id": 0}))["occasions"][0]["ref"]["id"] == tournament["id"]

    # Still nachgerechnet (Neuberechnung, Nachtrag): kein Anlass, auch wenn das Ereignis einen nennt.
    async def marker_for(self, key):
        return "rc-1"

    monkeypatch.setattr(recount.Decider, "marker_for", marker_for)
    await flow.db.match_commendations.insert_one({"id": "lob-1", "from_user_id": paula["id"], "to_user_id": max_["id"], "match_id": match["id"]})
    occ = reason.occasion("match", ref={"type": "tournament", "id": tournament["id"]}, at=now_utc().isoformat())
    await badges.evaluate_user_progress(paula["id"], {"match"}, occasion=occ)
    lob = await award_of(flow, paula, "lob_1")
    assert lob["recount_id"] == "rc-1" and "ref" not in lob["context"]["reason"]


# ------------------------------------------------------------------ Warteschlange: verschiedene Anlässe

def queued_occasion(event, tournament_id, at=None):
    return reason.occasion(event, ref={"type": "tournament", "id": tournament_id}, at=at)


async def run_queue(monkeypatch, *, during=None) -> list:
    """Die Warteschlange einmal abarbeiten - und mitschreiben, mit welchem Anlass ausgewertet wird."""
    seen = []

    async def evaluator(user_id, sources=None, legacy=True, *, announce=None, occasion=None):
        seen.append(occasion)
        if during:
            await during(user_id)
        return 0

    monkeypatch.setattr(achievement_queue, "evaluator", lambda: evaluator)
    await achievement_queue.process_queue()
    return seen


@pytest.mark.asyncio
async def test_queue_drops_the_occasion_when_two_events_disagree(flow, monkeypatch):
    paula = await flow.add_user(name="paula")
    # Turnier A abgeschlossen, kurz danach ein Spiel in Turnier B: welcher Anlass einen Erfolg brachte, weiß niemand.
    await achievement_queue.request_evaluation([paula["id"]], "tournament_completed", occasion=queued_occasion("tournament", "A"))
    await achievement_queue.request_evaluation([paula["id"]], "match_result", occasion=queued_occasion("match", "B"))
    assert await run_queue(monkeypatch) == [None]

    # Zwei Spiele im selben Turnier: ein Anlass, der spätere Zeitpunkt.
    await achievement_queue.request_evaluation([paula["id"]], "match_result", occasion=queued_occasion("match", "B", "2026-11-28T20:00:00+00:00"))
    await achievement_queue.request_evaluation([paula["id"]], "match_result", occasion=queued_occasion("match", "B", "2026-11-28T21:00:00+00:00"))
    await achievement_queue.request_evaluation([paula["id"]], "sweep")   # ohne Anlass: ändert nichts
    assert await run_queue(monkeypatch) == [queued_occasion("match", "B", "2026-11-28T21:00:00+00:00")]

    # Viele auf einmal (Massenweg) genauso.
    max_ = await flow.add_user(name="max")
    await achievement_queue.request_evaluation([paula["id"]], "x", occasion=queued_occasion("match", "C"))
    await achievement_queue.request_evaluation([paula["id"], max_["id"]], "y", occasion=queued_occasion("tournament", "D"))
    assert sorted(await run_queue(monkeypatch), key=str) == sorted([None, queued_occasion("tournament", "D")], key=str)


@pytest.mark.asyncio
async def test_later_evaluation_does_not_bring_back_an_older_occasion(flow, monkeypatch):
    paula = await flow.add_user(name="paula")
    await achievement_queue.request_evaluation([paula["id"]], "meeting_admission", occasion=queued_occasion("match", "ALT"))
    await flow.db.achievement_eval_queue.update_one({"user_id": paula["id"]}, {"$set": {"again_at": (now_utc() + timedelta(minutes=5)).isoformat()}})

    async def during(user_id):
        # Während der Auswertung kommt ein neues Spiel-Ergebnis in Turnier NEU.
        await achievement_queue.request_evaluation([user_id], "match_result", occasion=queued_occasion("match", "NEU"))

    assert await run_queue(monkeypatch, during=during) == [queued_occasion("match", "ALT")]
    entry = await flow.db.achievement_eval_queue.find_one({"user_id": paula["id"]}, {"_id": 0})
    assert entry["occasions"] == [queued_occasion("match", "NEU")], "der spätere Lauf überschreibt nichts"
    # Ohne neues Ereignis nimmt der spätere Lauf seinen Anlass mit.
    await flow.db.achievement_eval_queue.delete_many({})
    await achievement_queue.request_evaluation([paula["id"]], "meeting_admission", occasion=queued_occasion("match", "ALT"))
    await flow.db.achievement_eval_queue.update_one({"user_id": paula["id"]}, {"$set": {"again_at": (now_utc() + timedelta(minutes=5)).isoformat()}})
    await run_queue(monkeypatch)
    entry = await flow.db.achievement_eval_queue.find_one({"user_id": paula["id"]}, {"_id": 0})
    assert entry["occasions"] == [queued_occasion("match", "ALT")]


# ------------------------------------------------------------------ Zähler mit Turnier

@pytest.mark.asyncio
async def test_match_result_names_the_tournament_for_match_counters_only(flow):
    paula, max_ = await flow.add_user(name="paula"), await flow.add_user(name="max")
    tournament = await flow.create_tournament(title="Winter Cup 2026", status="live")
    match = await solo_match(flow, tournament, paula, max_)
    # Was die Zähler sehen: Paula hat GG gegeben (Spiel) und eine News gelesen (nicht vom Spiel).
    await flow.db.match_commendations.insert_one({"id": "lob-1", "from_user_id": paula["id"], "to_user_id": max_["id"], "match_id": match["id"]})
    await flow.db.news_reads.insert_one({"user_id": paula["id"], "news_id": "n-1", "read_at": "2026-11-01T10:00:00+00:00"})

    await notify_match_result_confirmed(flow.db, match)
    entry = await flow.db.achievement_eval_queue.find_one({"user_id": paula["id"]}, {"_id": 0})
    assert entry["occasions"] == [{"event": "match", "ref": {"type": "tournament", "id": tournament["id"]}, "at": "2026-11-28T22:41:00+00:00"}]
    await drain()

    lob, leser = await award_of(flow, paula, "lob_1"), await award_of(flow, paula, "leser_1")
    assert lob["context"]["reason"] == {"kind": "counter", "key": "commendations_given", "count": 1, "target": 1, "at": "2026-11-28T22:41:00+00:00",
                                        "ref": {"type": "tournament", "id": tournament["id"], "name": "Winter Cup 2026"}}
    assert lob["context"]["auto_progress"] is True, "der bisherige Inhalt bleibt"
    assert "ref" not in leser["context"]["reason"], "die News hat nicht das Spiel gebracht"

    # Umbenannt nach der Vergabe: es bleibt der Name von damals.
    await flow.db.tournaments.update_one({"id": tournament["id"]}, {"$set": {"title": "Neuer Name"}})
    texts = tier_texts(await mine(flow, paula))
    assert texts["lob_1"] == "Für dein erstes gegebenes GG beim Turnier „Winter Cup 2026“."
    assert texts["leser_1"] == "1 News gelesen."


# ------------------------------------------------------------------ Platzierung

@pytest.mark.asyncio
async def test_tournament_completion_names_the_place(flow, monkeypatch):
    paula, max_ = await flow.add_user(name="paula"), await flow.add_user(name="max")
    tournament = await flow.create_tournament(title="Herbst Cup", status="completed")
    real_refresh = achievement_counters.refresh

    async def refresh(user_id, sources=None, legacy=True):
        # Der Sieg steht wie nach dem Abschluss in den Zählern - beide haben einmal gewonnen, nur Paula hier.
        return {**await real_refresh(user_id, sources, legacy=legacy), "tournaments_won": 1}

    monkeypatch.setattr(achievement_counters, "refresh", refresh)
    await badges.on_tournament_completed(tournament["id"], [{"user_id": paula["id"], "rank": 1}, {"user_id": max_["id"], "rank": 4}])

    won = (await award_of(flow, paula, "sieger_1"))["context"]["reason"]
    assert (won["kind"], won["rank"], won["ref"]["name"]) == ("placement", 1, "Herbst Cup")
    holz = (await award_of(flow, max_, "neg_holzmedaille"))["context"]
    assert holz["tournament_id"] == tournament["id"]
    assert holz["reason"]["kind"] == "placement" and holz["reason"]["rank"] == 4 and holz["reason"]["ref"]["name"] == "Herbst Cup"
    # Max' Sieg stammt nicht aus diesem Turnier (Platz 4): kein Anlass.
    assert "ref" not in (await award_of(flow, max_, "sieger_1"))["context"]["reason"]

    assert tier_texts(await mine(flow, paula))["sieger_1"] == "Für Platz 1 beim Turnier „Herbst Cup“."
    texts = tier_texts(await mine(flow, max_))
    assert texts["neg_holzmedaille"] == "Vermerkt beim Turnier „Herbst Cup“.", "negativ: nie die Bedingung (Platz 4)"
    assert texts["sieger_1"] == "Für deinen ersten Turniersieg."


# ------------------------------------------------------------------ Verwaltung

@pytest.mark.asyncio
async def test_admin_award_without_and_incident_with_the_note_for_the_person(flow):
    admin = await flow.add_user(role="superadmin", name="chef")
    anna = await flow.add_user(name="anna")
    flow.act_as(admin)
    res = await flow.post("/api/admin/achievements/award", json={"user_id": anna["id"], "tier_code": "ehre_1", "note": "LAN-Abend intern"})
    assert res.status_code == 200, res.text
    res = await flow.post("/api/admin/achievements/trigger-incident", json={"user_id": anna["id"], "incident_type": "dispute_open", "note": "Runde 3"})
    assert res.status_code == 200, res.text

    ehre = (await award_of(flow, anna, "ehre_1"))["context"]
    assert ehre["note"] == "LAN-Abend intern" and ehre["reason"] == {"kind": "manual", "at": ehre["reason"]["at"]}
    streit = (await award_of(flow, anna, "neg_dispute"))["context"]
    assert streit["reason"]["kind"] == "manual" and streit["reason"]["note"] == "Runde 3"

    texts = tier_texts(await mine(flow, anna))
    assert texts["ehre_1"] == "Verliehen von der Vereinsleitung."
    assert texts["neg_dispute"] == "Verliehen von der Vereinsleitung – „Runde 3“."
    assert "LAN-Abend" not in str(await mine(flow, anna)), "die Notiz für das Protokoll bleibt intern"


@pytest.mark.asyncio
async def test_incident_from_a_match_names_its_tournament(flow):
    paula, max_ = await flow.add_user(name="paula"), await flow.add_user(name="max")
    tournament = await flow.create_tournament(title="Winter Cup 2026", status="live")
    match = await solo_match(flow, tournament, paula, max_)
    await badges.on_dispute_opened(paula["id"], match_id=match["id"])
    stored = (await award_of(flow, paula, "neg_dispute"))["context"]
    assert stored["match_id"] == match["id"]
    assert stored["reason"]["kind"] == "incident" and stored["reason"]["ref"] == {"type": "tournament", "id": tournament["id"], "name": "Winter Cup 2026"}
    assert tier_texts(await mine(flow, paula))["neg_dispute"] == "Vermerkt beim Turnier „Winter Cup 2026“."


@pytest.mark.asyncio
async def test_admin_negative_list_shows_no_reason(flow):
    """Die Verwaltung der Negativen (#2740): aus ``context`` nur Notiz und ob sie sichtbar bzw. von Hand ist - nicht der
    Grund mit Turniernamen (DATA_PROTECTION.md: den Satz sieht nur die Person selbst)."""
    admin = await flow.add_user(role="superadmin", name="chef")
    paula, max_ = await flow.add_user(name="paula"), await flow.add_user(name="max")
    tournament = await flow.create_tournament(title="Winter Cup 2026", status="live")
    match = await solo_match(flow, tournament, paula, max_)
    await badges.on_dispute_opened(paula["id"], match_id=match["id"])
    flow.act_as(admin)
    res = await flow.post("/api/admin/achievements/trigger-incident", json={"user_id": max_["id"], "incident_type": "dispute_open", "note": "Runde 3"})
    assert res.status_code == 200, res.text
    rows = (await flow.get("/api/admin/achievements/negative/awards")).json()
    contexts = {row["username"]: row["context"] for row in rows}
    assert contexts["max"] == {"manual": True, "note": "Runde 3", "note_visible": True}
    assert contexts["paula"] == {}
    assert "Winter Cup" not in str(rows) and "reason" not in str(rows)


@pytest.mark.asyncio
async def test_manual_incident_with_match_looks_nothing_up(flow, monkeypatch):
    """Von Hand verliehen (Vorfall mit ``match_id``): der Grund nutzt keinen Anlass - also auch keine Abfrage danach."""
    admin = await flow.add_user(role="superadmin", name="chef")
    paula, max_ = await flow.add_user(name="paula"), await flow.add_user(name="max")
    match = await solo_match(flow, await flow.create_tournament(title="Winter Cup 2026", status="live"), paula, max_)
    calls = []
    real = reason.resolve

    async def counting(db, occ):
        calls.append(occ)
        return await real(db, occ)

    monkeypatch.setattr(reason, "resolve", counting)
    flow.act_as(admin)
    res = await flow.post("/api/admin/achievements/trigger-incident",
                          json={"user_id": paula["id"], "incident_type": "dispute_open", "note": "Runde 3", "match_id": match["id"]})
    assert res.status_code == 200, res.text
    assert calls == []
    assert (await award_of(flow, paula, "neg_dispute"))["context"]["reason"]["kind"] == "manual"
    # Ein Vorfall über den Auslöser (nicht von Hand) holt den Namen weiter.
    await badges.on_dispute_opened(max_["id"], match_id=match["id"])
    assert len(calls) == 1


# ------------------------------------------------------------------ Alte Vergaben

@pytest.mark.asyncio
async def test_old_awards_get_a_sentence_from_the_tier(flow):
    paula = await flow.add_user(name="paula")
    await flow.db.user_achievements.insert_many([
        {"id": new_id(), "user_id": paula["id"], "tier_code": "spielmacher_5", "group_code": "spielmacher", "earned_at": "2025-03-01T10:00:00+00:00",
         "context": {"auto_progress": True, "current": 512, "target": 500}},
        {"id": new_id(), "user_id": paula["id"], "tier_code": "ehre_1", "group_code": "ehre", "earned_at": "2025-03-01T10:00:00+00:00",
         "context": {"manual": True, "by": "chef", "note": "nur Protokoll"}},
        {"id": new_id(), "user_id": paula["id"], "tier_code": "neg_holzmedaille", "group_code": "neg_holz", "earned_at": "2025-03-01T10:00:00+00:00",
         "context": {"tournament_id": "t-alt"}},
    ])
    texts = tier_texts(await mine(flow, paula))
    assert texts["spielmacher_5"] == "Für 500 gespielte Matches."
    assert texts["ehre_1"] == "Verliehen von der Vereinsleitung."
    assert texts["neg_holzmedaille"] is None, "Negatives ohne gespeicherten Grund verrät nichts"


# ------------------------------------------------------------------ Nur die eigenen Ansichten

@pytest.mark.asyncio
async def test_reason_only_in_own_views(flow):
    paula, max_ = await flow.add_user(name="paula"), await flow.add_user(name="max")
    admin = await flow.add_user(role="superadmin", name="chef")
    await flow.db.users.update_one({"id": paula["id"]}, {"$set": {"privacy_public_profile": True, "privacy_achievements_public": True}})
    flow.act_as(paula)
    assert (await flow.post("/api/achievements/me/ceremony/import", json={})).status_code == 200
    tournament = await flow.create_tournament(title="Winter Cup 2026", status="live")
    occasion = reason.occasion("match", ref={"type": "tournament", "id": tournament["id"]}, at=(now_utc() - timedelta(minutes=1)).isoformat())
    await flow.db.match_commendations.insert_one({"id": "lob-1", "from_user_id": paula["id"], "to_user_id": max_["id"], "match_id": "m-1"})
    await badges.evaluate_user_progress(paula["id"], {"match"}, occasion=occasion)
    award = await award_of(flow, paula, "lob_1")
    expected = "Für dein erstes gegebenes GG beim Turnier „Winter Cup 2026“."

    # Die eigene Zeremonie: zu jeder ungesehenen Stufe der Satz.
    flow.act_as(paula)
    state = (await flow.get("/api/achievements/me/ceremony")).json()
    assert state["unseen"] == ["lob_1"] and state["reasons"] == {"lob_1": expected}
    assert tier_texts(await mine(flow, paula))["lob_1"] == expected

    # Fremd, Verwaltung, Katalog, Teilen, Übersicht und Kachel: nichts davon.
    for viewer in (max_, admin, None, paula):
        flow.act_as(viewer)
        for url in (f"/api/achievements/user/{paula['id']}", "/api/achievements/overview", f"/api/achievements/award/{award['id']}",
                    "/api/achievements/groups?mine=true"):
            res = await flow.get(url)
            assert "reason_text" not in res.text and '"reason"' not in res.text and "Winter Cup" not in res.text, (url, viewer and viewer["username"])
    flow.act_as(paula)
    assert "reason_text" not in (await flow.get("/api/achievements/me/summary")).text
    # Fremde Zeremonie: leer.
    flow.act_as(max_)
    assert (await flow.get("/api/achievements/me/ceremony")).json().get("reasons", {}) == {}
