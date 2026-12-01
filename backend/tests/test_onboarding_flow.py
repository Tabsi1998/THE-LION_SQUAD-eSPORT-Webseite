"""Rundgang für neue Konten (#2690): wer ihn von selbst sieht, was der Server sich merkt und wann der Erfolg „Rundgang“
zählt. Abschluss setzt das Signal genau einmal, Überspringen nie, fremde Konten bleiben unberührt - und ein Client kann
das Signal nicht selbst melden. Alle Daten sind erfunden."""
import asyncio
import pathlib
import sys
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from spam_forms import form_fields  # noqa: E402
import achievement_catalog as catalog  # noqa: E402
import badges  # noqa: E402
from services import achievement_counters as counters  # noqa: E402
from services import onboarding  # noqa: E402

TOUR_TIER = next(tier["code"] for tier in catalog.ACHIEVEMENT_TIERS if tier.get("condition_key") == "onboarding_completed")
ALL_STEPS = list(onboarding.STEPS)


@pytest_asyncio.fixture
async def flow(monkeypatch):
    # Formular-Token und Zähler des Spamschutzes (#2067) brauchen das Server-Geheimnis.
    monkeypatch.setenv("JWT_SECRET", "spam-guard-aware-tests-secret-with-32-characters")
    instance, shutdown = make_flow()
    from routes import auth_routes

    monkeypatch.setattr(auth_routes, "send_template", AsyncMock(return_value={"ok": True}))
    monkeypatch.setattr(auth_routes, "_site_base_url", AsyncMock(return_value="https://verein.example"))
    try:
        await badges.seed_badges()
        yield instance
    finally:
        await shutdown()


async def tour_signal(flow, user_id: str) -> dict | None:
    return await flow.db[counters.SIGNALS].find_one({"user_id": user_id, "name": onboarding.TOUR_SIGNAL}, {"_id": 0})


async def tour_awards(flow, user_id: str) -> list[dict]:
    return await flow.db.user_achievements.find({"user_id": user_id, "tier_code": TOUR_TIER}, {"_id": 0, "tier_code": 1}).to_list(10)


async def new_account(flow, name: str) -> dict:
    """Ein Konto, das nach der Einführung des Rundgangs angelegt wurde."""
    user = await flow.add_user(name=name)
    await flow.db.users.update_one({"id": user["id"]}, {"$set": onboarding.new_account_fields()})
    return {**user, **onboarding.new_account_fields()}


def test_view_unterscheidet_neue_und_alte_konten():
    assert onboarding.view({"onboarding_auto": True})["auto"] is True
    assert onboarding.view({"onboarding_auto": True})["hint"] is False
    # Ältere Konten: nie von selbst, nur der Hinweis - bis er geschlossen oder der Rundgang gesehen ist.
    assert (onboarding.view({})["auto"], onboarding.view({})["hint"]) == (False, True)
    assert onboarding.view({"onboarding_hint_closed_at": "2026-12-01T10:00:00+00:00"})["hint"] is False
    assert onboarding.view({"onboarding_seen_at": "2026-12-01T10:00:00+00:00"})["hint"] is False
    seen_new = onboarding.view({"onboarding_auto": True, "onboarding_seen_at": "2026-12-01T10:00:00+00:00"})
    assert (seen_new["auto"], seen_new["hint"]) == (False, False)
    assert onboarding.view({"onboarding_auto": True, "onboarding_completed_at": "2026-12-01T10:00:00+00:00"})["auto"] is False
    assert onboarding.view(None)["steps"] == ALL_STEPS
    assert onboarding.all_steps_seen(reversed(ALL_STEPS)) and not onboarding.all_steps_seen(ALL_STEPS[:-1])


def test_das_signal_setzt_nur_der_server():
    assert counters.SIGNAL_RULES[onboarding.TOUR_SIGNAL]["server"] is True
    assert TOUR_TIER, "der Erfolg „Rundgang“ steht im Katalog"


@pytest.mark.asyncio
async def test_neue_registrierung_sieht_den_rundgang_von_selbst(flow):
    body = {"username": "kompassfuchs", "email": "kompassfuchs@lionsquad-test.at", "password": "testtest-42", "accept_privacy": True,
            "accept_terms": True, **form_fields("register")}
    response = await flow.post("/api/auth/register", json=body)
    assert response.status_code == 200, response.text
    stored = await flow.db.users.find_one({"username": "kompassfuchs"}, {"_id": 0, "id": 1, "onboarding_auto": 1})
    assert stored["onboarding_auto"] is True
    flow.act_as({"id": stored["id"], "username": "kompassfuchs", "role": "user"})
    state = await flow.get("/api/users/me/onboarding")
    assert state.status_code == 200, state.text
    assert (state.json()["auto"], state.json()["hint"]) == (True, False)


@pytest.mark.asyncio
async def test_alte_konten_bekommen_nur_den_hinweis(flow):
    old = await flow.add_user(name="altlöwe")
    flow.act_as(old)
    first = await flow.get("/api/users/me/onboarding")
    assert (first.json()["auto"], first.json()["hint"]) == (False, True)
    closed = await flow.post("/api/users/me/onboarding/hint/close")
    assert closed.status_code == 200, closed.text
    assert closed.json()["hint"] is False and closed.json()["hint_closed_at"]
    stamp = closed.json()["hint_closed_at"]
    again = await flow.post("/api/users/me/onboarding/hint/close")
    assert again.json()["hint_closed_at"] == stamp, "der erste Zeitpunkt bleibt"
    # Wiederholen geht trotzdem - und auch ein älteres Konto bekommt den Erfolg, wenn es bis zum Ende geht.
    done = await flow.post("/api/users/me/onboarding/complete", json={"steps": ALL_STEPS})
    assert done.status_code == 200 and done.json()["first"] is True
    assert len(await tour_awards(flow, old["id"])) == 1


@pytest.mark.asyncio
async def test_gesehen_merkt_der_server_und_ueberspringen_gibt_keinen_erfolg(flow):
    person = await new_account(flow, "springinsfeld")
    flow.act_as(person)
    seen = await flow.post("/api/users/me/onboarding/seen")
    assert seen.status_code == 200, seen.text
    assert seen.json()["auto"] is False and seen.json()["seen_at"]
    stamp = seen.json()["seen_at"]
    repeat = await flow.post("/api/users/me/onboarding/seen")
    assert repeat.json()["seen_at"] == stamp
    # Übersprungen: nur „gesehen“ - kein Signal, kein Abschluss, kein Erfolg.
    assert await tour_signal(flow, person["id"]) is None
    stored = await flow.db.users.find_one({"id": person["id"]}, {"_id": 0, "onboarding_completed_at": 1})
    assert "onboarding_completed_at" not in stored
    values = await counters.compute(person["id"], {"onboarding_completed"}, legacy=False)
    assert values["onboarding_completed"] == 0
    assert await tour_awards(flow, person["id"]) == []


@pytest.mark.asyncio
async def test_abschluss_braucht_alle_schritte(flow):
    person = await new_account(flow, "halbweg")
    flow.act_as(person)
    short = await flow.post("/api/users/me/onboarding/complete", json={"steps": ALL_STEPS[:-1]})
    assert short.status_code == 400
    assert (await flow.post("/api/users/me/onboarding/complete", json={"steps": []})).status_code == 422
    assert await tour_signal(flow, person["id"]) is None


@pytest.mark.asyncio
async def test_abschluss_setzt_das_signal_genau_einmal(flow):
    person = await new_account(flow, "kompassträger")
    flow.act_as(person)
    done = await flow.post("/api/users/me/onboarding/complete", json={"steps": ALL_STEPS})
    assert done.status_code == 200, done.text
    body = done.json()
    assert body["completed"] is True and body["first"] is True and body["newly_awarded"] >= 1
    assert body["completed_at"] and body["seen_at"], "fertig heißt auch gesehen"
    assert body["auto"] is False and body["hint"] is False
    signal = await tour_signal(flow, person["id"])
    assert signal["count"] == 1
    assert len(await tour_awards(flow, person["id"])) == 1
    # Ein wiederholter Rundgang zählt nicht noch einmal - auch nicht an einem anderen Tag.
    stamp = body["completed_at"]
    await flow.db[counters.SIGNALS].update_one({"user_id": person["id"], "name": onboarding.TOUR_SIGNAL}, {"$set": {"days": {"2026-11-30": 1}}})
    repeat = await flow.post("/api/users/me/onboarding/complete", json={"steps": ALL_STEPS})
    assert repeat.status_code == 200
    assert (repeat.json()["first"], repeat.json()["newly_awarded"], repeat.json()["completed_at"]) == (False, 0, stamp)
    signal = await tour_signal(flow, person["id"])
    assert signal["count"] == 1
    assert len(await tour_awards(flow, person["id"])) == 1


@pytest.mark.asyncio
async def test_zwei_gleichzeitige_abschluesse_zaehlen_einmal(flow):
    person = await new_account(flow, "doppeltipp")
    results = await asyncio.gather(onboarding.finish_tour(flow.db, person["id"]), onboarding.finish_tour(flow.db, person["id"]))
    assert sorted(results) == [False, True]
    signal = await tour_signal(flow, person["id"])
    assert signal["count"] == 1


@pytest.mark.asyncio
async def test_scheitert_das_zaehlen_bleibt_der_abschluss_offen(flow, monkeypatch):
    person = await new_account(flow, "wackelkontakt")
    real = counters.record_signal

    async def broken(*_args, **_kwargs):
        raise RuntimeError("Datenbank weg")

    monkeypatch.setattr(counters, "record_signal", broken)
    with pytest.raises(RuntimeError):
        await onboarding.finish_tour(flow.db, person["id"])
    stored = await flow.db.users.find_one({"id": person["id"]}, {"_id": 0, "onboarding_completed_at": 1})
    assert "onboarding_completed_at" not in stored, "der nächste Versuch zählt"
    monkeypatch.setattr(counters, "record_signal", real)
    retried = await onboarding.finish_tour(flow.db, person["id"])
    assert retried is True
    assert (await tour_signal(flow, person["id"]))["count"] == 1


@pytest.mark.asyncio
async def test_fremde_konten_bleiben_unberuehrt(flow):
    anna = await new_account(flow, "anna-probe")
    bernd = await new_account(flow, "bernd-probe")
    flow.act_as(anna)
    assert (await flow.post("/api/users/me/onboarding/seen")).status_code == 200
    assert (await flow.post("/api/users/me/onboarding/complete", json={"steps": ALL_STEPS})).status_code == 200
    stored = await flow.db.users.find_one({"id": bernd["id"]}, {"_id": 0, **{field: 1 for field in onboarding.FIELDS}})
    assert stored == {"onboarding_auto": True}
    assert await tour_signal(flow, bernd["id"]) is None
    assert await tour_awards(flow, bernd["id"]) == []
    flow.act_as(bernd)
    state = await flow.get("/api/users/me/onboarding")
    assert state.json()["auto"] is True
    # Ohne Anmeldung gibt es nichts.
    flow.act_as(None)
    assert (await flow.get("/api/users/me/onboarding")).status_code == 401
    assert (await flow.post("/api/users/me/onboarding/complete", json={"steps": ALL_STEPS})).status_code == 401


@pytest.mark.asyncio
async def test_ein_client_kann_das_signal_nicht_selbst_melden(flow):
    person = await new_account(flow, "abkürzer")
    flow.act_as(person)
    single = await flow.post("/api/achievements/signal", json={"name": onboarding.TOUR_SIGNAL})
    assert single.status_code == 200 and single.json() == {"accepted": False, "reason": "unknown"}
    batch = await flow.post("/api/achievements/signals", json={"items": [{"name": onboarding.TOUR_SIGNAL}]})
    assert batch.status_code == 200 and batch.json()["accepted"] == 0
    assert await tour_signal(flow, person["id"]) is None
    assert await tour_awards(flow, person["id"]) == []


@pytest.mark.asyncio
async def test_auskunft_und_loeschung(flow):
    from routes.dsgvo_routes import _user_data_export
    from services import account_erasure

    person = await new_account(flow, "datenprobe")
    flow.act_as(person)
    assert (await flow.post("/api/users/me/onboarding/complete", json={"steps": ALL_STEPS})).status_code == 200
    assert (await flow.post("/api/users/me/onboarding/hint/close")).status_code == 200
    export = await _user_data_export(flow.db, person["id"])
    assert set(onboarding.FIELDS) <= set(export["user"])
    assert set(onboarding.FIELDS) <= account_erasure.profile_fields_to_clear()
    assert (await flow.post("/api/dsgvo/anonymize-me")).status_code == 200
    gone = await flow.db.users.find_one({"id": person["id"]}, {"_id": 0})
    assert not set(onboarding.FIELDS) & set(gone)
