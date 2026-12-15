"""Statistik der Getränke-Strichliste für die Kasse (#2633, Stufe 2, Teil 2 - Entscheidung vom 30.11.).

- Nur Finanzen (Vorstand bzw. Kassier): die Turnierleitung und Mitglieder bekommen 403.
- Je Person und Getränk, Striche je Wiener Stunde (Lücken als 0), Verbrauch je Getränk, Vergleich zwischen Events.
- Zurückgenommene Striche zählen nicht, stehen nur als Anzahl da (das Protokoll bleibt).
- CSV ohne Mail-Adresse und Konto-Kennung, jeder Abruf im Protokoll.
- Geschwärzte Namen (Kontolöschung) bleiben geschwärzt.

Namen sind erfunden; Dolibarr ist nicht im Spiel. Die Uhr steht (jeder Aufruf eine Sekunde weiter).
"""
import pathlib
import sys
from datetime import timedelta

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from test_event_tally_flow import (  # noqa: E402,F401
    clock, enable, flow, key_of, own_mark, person, setup_event,
)


async def stats_setup(flow, clock):
    """Silvester ab 21 Uhr Wien: Paula zwei Bier und eine Cola, Max ein Bier zwei Stunden später, eine Cola zurückgenommen."""
    leitung, event, people = await setup_event(flow)
    drinks = await enable(flow, leitung, event)
    bier, cola = drinks["Bier"], drinks["Cola"]
    for drink in (bier, bier, cola):
        assert (await own_mark(flow, people["paula"], event, drink)).status_code == 200
    clock.moment += timedelta(hours=2)
    assert (await own_mark(flow, people["max"], event, bier)).status_code == 200
    taken = (await own_mark(flow, people["max"], event, cola)).json()["mark"]
    flow.act_as(people["max"])
    assert (await flow.post(f"/api/events/{event['id']}/tally/marks/{taken['id']}/revoke")).status_code == 200
    kassier = await person(flow, "kassier", areas=["finance"])
    return leitung, event, people, kassier, bier, cola


async def stats(flow, kassier, event):
    flow.act_as(kassier)
    response = await flow.get(f"/api/admin/events/{event['id']}/tally/stats")
    assert response.status_code == 200, response.text
    return response.json()


def csv_lines(response):
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/csv")
    return response.text.lstrip("﻿").splitlines()


@pytest.mark.asyncio
async def test_cashier_sees_people_hours_and_drinks_without_revoked_marks(flow, clock):
    _leitung, event, people, kassier, bier, cola = await stats_setup(flow, clock)
    data = await stats(flow, kassier, event)

    assert data["totals"] == {"marks": 4, "revoked": 1, "total_cents": 1250, "guests": 2, "peak_label": "21:00", "peak_count": 3,
                              "paid_cents": 0, "payments": 0, "payments_revoked": 0, "split_payers": 0}
    assert [(row["name"], row["count"], row["total_cents"], row["share"]) for row in data["drinks"]] == [
        ("Bier", 3, 1050, 75.0), ("Cola", 1, 200, 25.0)], "meistgetrunken zuerst, die zurückgenommene Cola zählt nicht"

    by_name = {row["name"]: row for row in data["people"]}
    assert set(by_name) == {"paula", "max"}
    assert by_name["paula"]["drinks"] == {bier["id"]: 2, cola["id"]: 1} and by_name["paula"]["total_cents"] == 900
    assert by_name["max"]["drinks"] == {bier["id"]: 1, cola["id"]: 0} and by_name["max"]["count"] == 1
    assert "lena" not in by_name, "wer nichts getrunken hat, steht nicht in der Statistik"

    # Wiener Stunden (UTC+1 im Winter), die Stunde dazwischen mit 0.
    assert [(row["label"], row["count"]) for row in data["hours"]] == [("21:00", 3), ("22:00", 0), ("23:00", 1)]
    assert data["hours"][0]["drinks"] == {bier["id"]: 2, cola["id"]: 1}
    assert data["hours"][0]["start"].startswith("2026-12-31T20:00")


@pytest.mark.asyncio
async def test_only_finance_sees_the_statistics_not_the_tournament_lead_or_members(flow, clock):
    leitung, event, people, kassier, _bier, _cola = await stats_setup(flow, clock)
    paths = [f"/api/admin/events/{event['id']}/tally/stats", f"/api/admin/events/{event['id']}/tally/stats/export",
             "/api/admin/tallies/stats", "/api/admin/tallies/stats/export"]
    for who in (leitung, people["paula"]):
        flow.act_as(who)
        for path in paths:
            assert (await flow.get(path)).status_code == 403, (who["username"] if "username" in who else who["id"], path)
    flow.act_as(None)
    for path in paths:
        assert (await flow.get(path)).status_code == 401, path
    flow.act_as(kassier)
    for path in paths:
        assert (await flow.get(path)).status_code == 200, path

    # Die Übersicht sagt dem Web, ob es die Statistik zeigen darf.
    flow.act_as(leitung)
    assert (await flow.get("/api/admin/tallies")).json()["can_see_stats"] is False
    flow.act_as(kassier)
    assert (await flow.get("/api/admin/tallies")).json()["can_see_stats"] is True


@pytest.mark.asyncio
async def test_csv_exports_have_no_mail_or_account_ids_and_are_logged(flow, clock):
    _leitung, event, people, kassier, _bier, _cola = await stats_setup(flow, clock)
    flow.act_as(kassier)
    base = f"/api/admin/events/{event['id']}/tally/stats/export"

    lines = csv_lines(await flow.get(base))
    assert lines[0] == "Name;Art;Bier;Cola;Striche;Summe €;Bezahlt €;Zahlungen"
    assert lines[1:] == ["max;Angemeldet;1;0;1;3,50;0,00;0", "paula;Angemeldet;2;1;3;9,00;0,00;0"]

    hours = csv_lines(await flow.get(base, params={"view": "hours"}))
    assert hours == ["Stunde ab;Bier;Cola;Striche", "31.12.2026 21:00;2;1;3", "31.12.2026 22:00;0;0;0", "31.12.2026 23:00;1;0;1"]

    drinks = csv_lines(await flow.get(base, params={"view": "drinks"}))
    assert drinks == ["Getränk;Striche;Anteil %;Summe €", "Bier;3;75,0;10,50", "Cola;1;25,0;2,00"]

    compare = csv_lines(await flow.get("/api/admin/tallies/stats/export"))
    assert compare[0] == "Event;Datum;Gäste mit Strichen;Striche;Striche je Gast;Summe €;Bier;Cola"
    assert compare[1] == "Silvesterparty;31.12.2026;2;4;2,0;12,50;3;1"

    everything = "\n".join(lines + hours + drinks + compare)
    for user in people.values():
        assert user["id"] not in everything and "@lionsquad-test.at" not in everything
    assert (await flow.get(base, params={"view": "geheim"})).status_code == 400
    assert await flow.db.audit_logs.count_documents({"action": "event.tally.stats_export", "target_id": event["id"]}) == 3
    assert await flow.db.audit_logs.count_documents({"action": "event.tally.compare_export"}) == 1


@pytest.mark.asyncio
async def test_redacted_names_stay_redacted_in_the_statistics(flow, clock):
    _leitung, event, people, kassier, _bier, _cola = await stats_setup(flow, clock)
    flow.act_as(people["paula"])
    assert (await flow.post("/api/dsgvo/anonymize-me")).status_code == 200

    data = await stats(flow, kassier, event)
    names = [row["name"] for row in data["people"]]
    assert "paula" not in names and "Gelöschter User" in names
    hidden = next(row for row in data["people"] if row["name"] == "Gelöschter User")
    assert hidden["redacted"] is True and hidden["count"] == 3 and hidden["tag"] == "", "Zahlen bleiben für die Kasse"
    assert data["totals"]["total_cents"] == 1250

    flow.act_as(kassier)
    text = "\n".join(csv_lines(await flow.get(f"/api/admin/events/{event['id']}/tally/stats/export")))
    assert "paula" not in text and "Gelöschter User" in text


@pytest.mark.asyncio
async def test_compare_lists_events_newest_first_and_adds_up_drinks_by_name(flow, clock):
    leitung, event, people, kassier, _bier, _cola = await stats_setup(flow, clock)
    # Ein zweites Event ohne Striche, aber mit Strichliste - es steht mit 0 da.
    flow.act_as(leitung)
    later = (await flow.post("/api/events", json={"name": "Neujahrsbrunch", "status": "registration_open", "visibility": "public",
                                                  "has_registration": True, "start_date": "2027-01-06T10:00:00+00:00"})).json()
    await enable(flow, leitung, later, drinks=(("Bier", "4"),))
    # Ein Event mit ausgeschalteter Strichliste und ohne Striche fehlt.
    other = (await flow.post("/api/events", json={"name": "Ohne Getränke", "status": "registration_open", "visibility": "public",
                                                  "start_date": "2027-02-01T10:00:00+00:00"})).json()
    assert (await flow.put(f"/api/admin/events/{other['id']}/tally", json={"enabled": False})).status_code == 200

    flow.act_as(kassier)
    data = (await flow.get("/api/admin/tallies/stats")).json()
    assert [(row["name"], row["marks"], row["guests"], row["per_guest"]) for row in data["events"]] == [
        ("Neujahrsbrunch", 0, 0, 0.0), ("Silvesterparty", 4, 2, 2.0)]
    assert [(drink["name"], drink["count"]) for drink in data["drinks"]] == [("Bier", 3), ("Cola", 1)]
    assert data["events"][1]["drinks"] == {"bier": 3, "cola": 1}
    assert data["events"][0]["drinks"] == {"bier": 0, "cola": 0}
