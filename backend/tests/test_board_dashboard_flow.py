"""Vorstands-Dashboard und Jahresbericht (#1694): nur für den Vorstand (Bereich Vereinsverwaltung), nur Summen, Verlauf über fünf
Jahre, Helferstunden aus dem Dienstplan, Einnahmen und Ausgaben aus den Bankkonten in Dolibarr - ohne Umbuchungen und ohne
Eröffnungssaldo. Der Jahresbericht ist das eine PDF des Vereinsjahrs (#1959); Geldbeträge stehen darin nur für die
Vereinsverwaltung. Die Uhr steht fest (16.12.2026). Erfundene Daten, keine echten Personen."""
import json
import pathlib
import sys
from datetime import date, datetime, timezone

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from dolibarr_fake import API_KEY, BASE_URL, FakeDolibarr  # noqa: E402
from flow_harness import make_flow  # noqa: E402
from services import board_dashboard, club_year, dolibarr_client, dolibarr_identity, sponsor_report  # noqa: E402
from services.secret_store import encrypt_secret  # noqa: E402

fitz = pytest.importorskip("pymupdf", reason="pymupdf liest die erzeugten PDFs")

NOW = datetime(2026, 12, 16, 10, 0, tzinfo=timezone.utc)
TODAY = date(2026, 12, 16)
URL = "/api/admin/vorstand"
REPORT = "/api/admin/vereinsjahr"


@pytest_asyncio.fixture
async def flow(monkeypatch):
    for module in (sponsor_report, club_year, board_dashboard):
        monkeypatch.setattr(module, "now_moment", lambda: NOW)
    for module in (club_year, board_dashboard):
        monkeypatch.setattr(module, "today", lambda: TODAY)
    board_dashboard.reset_cache()
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        board_dashboard.reset_cache()
        await shutdown()


@pytest.fixture
def fake(monkeypatch):
    instance = FakeDolibarr()
    monkeypatch.setattr(dolibarr_client, "_transport", instance.transport())
    monkeypatch.setattr(dolibarr_client, "RETRY_PAUSES", (0, 0))
    dolibarr_identity.reset_cache()
    return instance


async def connect(flow):
    await flow.db.settings.update_one({"id": "dolibarr"}, {"$set": {
        "id": "dolibarr", "mode": "live", "environment": "production", "base_url": BASE_URL, "api_key": encrypt_secret(API_KEY),
        "instance": "verein", "entity": 1,
    }}, upsert=True)


_LINE_IDS = iter(range(100, 100000))


def line(day: str, amount: str, kind: str = "VIR", account: int = 1, line_id: int | None = None) -> dict:
    moment = datetime.fromisoformat(f"{day}T10:00:00+00:00")
    return {"id": str(line_id or next(_LINE_IDS)), "fk_account": account, "dateo": int(moment.timestamp()), "amount": amount,
            "fk_type": kind, "label": "Testbuchung"}


async def vorstand(flow, area: str = "club"):
    user = await flow.add_user(role="player", name="vorstand")
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"areas": [area]}})
    user["areas"] = [area]
    flow.act_as(user)
    return user


async def seed(flow):
    db = flow.db
    await db.memberships.insert_many(
        [{"id": f"m{i}", "user_id": f"mu{i}", "member_status": "active", "member_since": "2020-05-01"} for i in range(4)]
        + [{"id": "m-new", "user_id": "mu-new", "member_status": "active", "member_since": "2026-03-01"},
           {"id": "m-honor", "user_id": "mu-honor", "member_status": "honorary", "member_since": "2022"},
           # ausgetreten 2025 - zählt 2024 noch, 2025 als Austritt, 2026 nicht mehr
           {"id": "m-left", "user_id": "mu-left", "member_status": "former", "member_since": "2023-02-01",
            "dolibarr": {"membership_ends": "2025-06-30"}},
           # ehemalig ohne bekanntes Ende - fehlt im Verlauf, steht als Hinweis da
           {"id": "m-unknown", "user_id": "mu-unknown", "member_status": "former", "member_since": "2021"},
           {"id": "m-pending", "user_id": "mu-pending", "member_status": "pending", "member_since": "2026-06-01"}])
    await db.events.insert_many([
        {"id": "e1", "name": "Probe-LAN", "status": "published", "visibility": "public", "start_date": "2026-03-07T14:00:00+01:00"},
        {"id": "e-intern", "name": "Intern", "status": "published", "visibility": "members", "start_date": "2026-04-01T10:00:00+02:00"},
        {"id": "e-old", "name": "Alt-LAN", "status": "published", "start_date": "2025-05-10T14:00:00+02:00"},
        {"id": "e-draft", "name": "Entwurf", "status": "draft", "start_date": "2026-05-10T14:00:00+02:00"},
        {"id": "e-future", "name": "Zukunft", "status": "published", "start_date": "2026-12-28T10:00:00+01:00"},
    ])
    await db.event_registrations.insert_many([
        {"id": "r1", "user_id": "mu0", "event_id": "e1", "status": "checked_in", "companion_count": 2},
        {"id": "r2", "user_id": "gast-1", "event_id": "e1", "status": "checked_in"},
        {"id": "r3", "user_id": "mu1", "event_id": "e1", "status": "registered"},
        {"id": "r4", "user_id": "mu2", "event_id": "e-intern", "status": "checked_in"},
        {"id": "r5", "user_id": "mu3", "event_id": "e-old", "status": "checked_in"},
        {"id": "r6", "user_id": "mu3", "event_id": "e-future", "status": "checked_in"},
    ])
    await db.tournaments.insert_many([
        {"id": "t1", "title": "Probe-Cup", "status": "completed", "start_date": "2026-05-02T12:00:00+02:00", "league_context": None},
        {"id": "t-liga", "title": "Liga", "status": "completed", "start_date": "2026-07-03T12:00:00+02:00", "league_context": {"league_id": "l1"}},
    ])
    await db.tournament_registrations.insert_many([
        {"id": "tr1", "user_id": "mu-new", "tournament_id": "t1", "status": "approved"},
        {"id": "tr2", "user_id": "gast-2", "tournament_id": "t1", "status": "approved"},
        {"id": "tr3", "user_id": "mu1", "tournament_id": "t1", "status": "withdrawn"},
        {"id": "tr4", "user_id": "mu1", "tournament_id": "t-liga", "status": "approved"},
    ])
    await db.duty_shifts.insert_many([
        {"id": "d1", "event_id": "e1", "user_id": "mu0", "kind": "duty", "start_at": "2026-03-07T13:00:00+00:00", "done_state": "done", "done_minutes": 150},
        {"id": "d2", "event_id": "e1", "user_id": "mu-honor", "kind": "duty", "start_at": "2026-03-07T13:00:00+00:00", "done_state": "done", "done_minutes": 90},
        {"id": "d3", "event_id": "e1", "user_id": "mu1", "kind": "duty", "start_at": "2026-03-07T13:00:00+00:00", "done_state": "no_show", "done_minutes": 0},
        {"id": "d4", "event_id": "e1", "user_id": "mu0", "kind": "break", "start_at": "2026-03-07T15:00:00+00:00", "done_state": "done", "done_minutes": 30},
        {"id": "d5", "event_id": "e-old", "user_id": "mu0", "kind": "duty", "start_at": "2025-05-10T12:00:00+00:00", "done_state": "done", "done_minutes": 60},
        {"id": "d6", "event_id": "e1", "user_id": "mu2", "kind": "duty", "start_at": "2026-03-07T13:00:00+00:00", "done_state": "done",
         "done_minutes": 600, "removed": True},
    ])


def bank(fake):
    fake.bank_accounts.append({"id": 2, "ref": "KASSA", "label": "Kassa", "currency_code": "EUR", "clos": "0"})
    fake.bank_lines = {
        1: [line("2026-01-01", "5000.00", "SOLD"),              # Eröffnungssaldo zählt nicht
            line("2026-02-10", "1200.50"), line("2026-03-07", "-300.25", "CB"),
            line("2026-04-01", "-200.00", line_id=11),        # Umbuchung ab Girokonto …
            line("2026-06-01", "-20.00", "CB"),               # Ausgabe am Girokonto …
            line("2025-08-01", "800.00"), line("2025-09-01", "-100.00")],
        2: [line("2026-04-01", "200.00", "LIQ", account=2, line_id=21),   # … auf die Kassa
            line("2026-06-01", "20.00", "LIQ", account=2),                # … und am selben Tag 20 € bar in die Kassa
            line("2026-05-05", "49.75", "LIQ", account=2)],
    }
    # Nur die echte Umbuchung ist in Dolibarr beidseitig verknüpft; das 20-€-Paar ist Zufall.
    link = {"url": "/compta/bank/line.php?rowid=", "label": "(banktransfert)", "type": "banktransfert"}
    fake.bank_links = {11: [{**link, "url_id": 21, "fk_bank": 11}], 21: [{**link, "url_id": 11, "fk_bank": 21}]}


def pdf_text(data: bytes) -> str:
    return " ".join("\n".join(page.get_text() for page in fitz.open(stream=data, filetype="pdf")).split())


@pytest.mark.asyncio
async def test_only_the_board_area(flow):
    for role in ("player", "tournament_admin"):
        flow.act_as(await flow.add_user(role=role))
        assert (await flow.get(URL)).status_code == 403, role
    for area in ("content", "finance"):
        await vorstand(flow, area)
        assert (await flow.get(URL)).status_code == 403, area
    await vorstand(flow, "club")
    assert (await flow.get(URL)).status_code == 200
    flow.act_as(None)
    assert (await flow.get(URL)).status_code == 401


@pytest.mark.asyncio
async def test_a_board_position_is_enough(flow):
    kassier = await flow.add_user(role="player", name="kassier")
    await flow.db.board_positions.insert_one({"id": "kassier", "slug": "kassier", "title_male": "Kassier", "user_id": kassier["id"],
                                              "deputy_user_id": None, "is_active": True})
    flow.act_as(kassier)
    assert (await flow.get(URL)).status_code == 200


@pytest.mark.asyncio
async def test_numbers_and_trend_are_only_sums(flow):
    await seed(flow)
    await vorstand(flow)
    response = await flow.get(URL, params={"jahr": "2026"})
    assert response.status_code == 200, response.text
    body = response.json()
    tiles = body["tiles"]
    # Mitglieder am Jahresende 2026: vier seit 2020, die Neue, das Ehrenmitglied - die Ausgetretene nicht mehr.
    assert (tiles["members"], tiles["members_new"], tiles["members_left"], tiles["active_now"]) == (6, 1, 0, 6)
    # Events: Probe-LAN und das interne Event (kein Entwurf, nichts in der Zukunft); Besuche 3 + 1 + 1 Check-ins samt Begleitung.
    assert (tiles["events"], tiles["visits"]) == (2, 5)
    # Turniere ohne Liga; zurückgezogen zählt nicht.
    assert (tiles["tournaments"], tiles["participations"]) == (1, 2)
    # 150 + 90 Minuten geleistet; Pause, nicht erschienen und entfernt zählen nicht.
    assert (tiles["hours"], tiles["shifts"], tiles["helpers"]) == (4.0, 2, 2)
    # Aktiv dabei: mu0 (Check-in, Dienst), mu2 (Check-in), mu-new (Turnier), mu-honor (Dienst) - keine Gäste.
    assert tiles["active_members"] == 4
    trend = {row["year"]: row for row in body["trend"]}
    assert sorted(trend) == [2022, 2023, 2024, 2025, 2026]
    assert (trend[2022]["total"], trend[2022]["new"]) == (5, 1)
    assert (trend[2024]["total"], trend[2025]["total"], trend[2025]["left"]) == (6, 5, 1)
    assert (trend[2025]["events"], trend[2025]["visits"], trend[2025]["hours"]) == (1, 1, 1.0)
    assert body["unknown_exit"] == 1
    # Ohne Dolibarr: der Grund statt Nullen.
    assert body["finance"]["status"] == "off" and body["tiles"]["income"] is None
    text = json.dumps(body, ensure_ascii=False)
    for secret in ("mu0", "mu-new", "gast-1", "Probe-LAN", "Probe-Cup", "@"):
        assert secret not in text, secret


@pytest.mark.asyncio
async def test_income_and_expenses_from_dolibarr(flow, fake):
    await connect(flow)
    bank(fake)
    await vorstand(flow)
    body = (await flow.get(URL, params={"jahr": "2026"})).json()
    finance = body["finance"]
    assert finance["status"] == "ok", finance
    assert finance["transfers"] == 1
    years = {row["year"]: row for row in finance["years"]}
    # Die 20 € am selben Tag auf zwei Konten sind keine Umbuchung - ohne Verknüpfung in Dolibarr zählen beide.
    assert years[2026] == {"year": 2026, "income": 127025, "expenses": 32025, "balance": 95000}
    assert years[2025] == {"year": 2025, "income": 80000, "expenses": 10000, "balance": 70000}
    assert (body["tiles"]["income"], body["tiles"]["expenses"], body["tiles"]["balance"]) == (127025, 32025, 95000)
    # Ein Abruf je Konto, über die fünf Jahre des Verlaufs bis heute (keine vordatierten Buchungen) - ``dateo`` ohne
    # Kurznamen, das geht in jeder Dolibarr-Version.
    assert fake.bank_line_filters[-1] == "(dateo:>=:'2022-01-01') and (dateo:<=:'2026-12-16')"
    # Nachgefragt wird nur bei den beiden möglichen Paaren, nicht bei jeder Buchung.
    assert len(fake.bank_link_calls) == 2 and 11 in fake.bank_link_calls
    assert "Testbuchung" not in json.dumps(body, ensure_ascii=False)


@pytest.mark.asyncio
async def test_old_dolibarr_without_links_counts_pairs_as_transfers(flow, fake):
    """Kennt Dolibarr den Links-Endpunkt nicht (404), ist eine Umbuchung nicht sicher auszuschließen: Jedes Paar gilt als
    Umbuchung, statt voll bei Einnahmen und Ausgaben zu stehen - und nach der ersten 404 fragt der Abruf nicht weiter."""
    await connect(flow)
    bank(fake)
    fake.bank_links_known = False
    await vorstand(flow)
    finance = (await flow.get(URL, params={"jahr": "2026"})).json()["finance"]
    assert finance["status"] == "ok", finance
    assert finance["transfers"] == 2
    years = {row["year"]: row for row in finance["years"]}
    assert years[2026] == {"year": 2026, "income": 125025, "expenses": 30025, "balance": 95000}
    assert len(fake.bank_link_calls) == 1


@pytest.mark.asyncio
async def test_dashboard_preview_and_pdf_read_dolibarr_once(flow, fake):
    """Dashboard, Vorschau und PDF desselben Jahres rechnen nur einmal - Dolibarr wird nicht je Abruf neu gelesen."""
    await connect(flow)
    bank(fake)
    await vorstand(flow)
    assert (await flow.get(URL, params={"jahr": "2026"})).status_code == 200
    calls = len(fake.bank_line_filters)
    assert (await flow.get(f"{REPORT}/pdf", params={"jahr": "2026"})).status_code == 200
    assert (await flow.get(f"{REPORT}/vorschau.png", params={"jahr": "2026"})).status_code == 200
    assert (await flow.get(URL, params={"jahr": "2026"})).status_code == 200
    assert len(fake.bank_line_filters) == calls
    assert (await flow.get(URL, params={"jahr": "2025"})).status_code == 200
    assert len(fake.bank_line_filters) > calls


@pytest.mark.asyncio
async def test_missing_bank_right_says_why(flow, fake):
    await connect(flow)
    fake.bank_readable = False
    await vorstand(flow)
    body = (await flow.get(URL)).json()
    assert body["finance"]["status"] == "forbidden"
    assert "Bankkonten einsehen" in body["finance"]["text"]


def test_transfer_candidates_need_two_accounts_same_day_same_amount():
    lines = [line("2026-04-01", "-50.00"), line("2026-04-01", "50.00"),             # dasselbe Konto: echte Buchungen
             line("2026-04-02", "-70.00"), line("2026-04-03", "70.00", account=2),  # anderer Tag: keine Umbuchung
             line("2026-04-04", "-30.00"), line("2026-04-04", "30.00", account=2), line("2026-04-04", "30.00", account=3)]
    clean = board_dashboard.clean_lines(lines, [2026])
    pairs = board_dashboard.transfer_pairs(clean)
    # Nur ein Paar: eine Abbuchung findet höchstens eine Gegenbuchung.
    assert [(out["cents"], inc["cents"], inc["account"]) for out, inc in pairs] == [(-3000, 3000, "2")]
    assert board_dashboard.sum_lines(clean, [2026], pairs)[2026] == {"income": 15000, "expenses": 12000}
    assert board_dashboard.sum_lines(clean, [2026], [])[2026] == {"income": 18000, "expenses": 15000}


@pytest.mark.asyncio
async def test_old_dolibarr_rejects_an_aliased_filter(flow, fake):
    """Bis Dolibarr 20 hat ``llx_bank`` in ``getLines`` keinen Kurznamen ``t`` - der Fake lehnt ``t.dateo`` ab wie dort."""
    await connect(flow)
    bank(fake)
    client = dolibarr_client.DolibarrClient(await dolibarr_client.load_settings(flow.db))
    with pytest.raises(dolibarr_client.DolibarrError):
        await client._rows("/bankaccounts/1/lines", {"sqlfilters": "(t.dateo:>=:'2026-01-01')"})
    rows = await client.bank_lines(1, date(2026, 1, 1), date(2026, 12, 31))
    assert rows and all(row["fk_account"] == 1 for row in rows)


@pytest.mark.asyncio
async def test_active_members_without_start_are_named(flow):
    await flow.db.memberships.insert_many([
        {"id": "m-a", "user_id": "mu-a", "member_status": "active", "member_since": "2024-01-10"},
        {"id": "m-b", "user_id": "mu-b", "member_status": "active"}])
    await vorstand(flow)
    body = (await flow.get(URL, params={"jahr": "2026"})).json()
    assert (body["tiles"]["active_now"], body["tiles"]["members"], body["unknown_since"]) == (2, 1, 1)


def test_euro_text():
    assert board_dashboard.euro(125025) == "1.250,25 €"
    assert board_dashboard.euro(-5) == "−0,05 €"
    assert board_dashboard.euro(95000, sign=True) == "+950,00 €"


@pytest.mark.asyncio
async def test_one_annual_report_with_money_only_for_the_board(flow, fake):
    """Es gibt einen Jahresbericht (Entscheidung des Obmanns): das PDF des Vereinsjahrs. Mit Vereinsverwaltung stehen darin
    Einnahmen und Ausgaben, für die Redaktion nicht - und im Dokument für Beamer und öffentliche Seite nie."""
    await seed(flow)
    await connect(flow)
    bank(fake)
    board = await vorstand(flow)
    view = (await flow.get(REPORT, params={"jahr": "2026"})).json()
    assert view["finance_pdf"] is True
    assert "finance" not in [row["key"] for row in view["document"]["sections"]]
    assert "€" not in json.dumps(view, ensure_ascii=False)
    response = await flow.get(f"{REPORT}/pdf", params={"jahr": "2026"})
    assert response.status_code == 200, response.text
    assert response.headers["x-report-filename"] == "vereinsjahr-2026.pdf"
    text = pdf_text(response.content)
    for part in ("Das Vereinsjahr 2026", "Einnahmen und Ausgaben", "JE JAHR: EINNAHMEN", "1.270,25 €", "320,25 €", "+950,00 €",
                 "800,00 € · 100,00 €", "HELFERSTUNDEN"):
        assert part in text, part
    for secret in ("Testbuchung", "Kassa"):
        assert secret not in text, secret
    preview = await flow.get(f"{REPORT}/vorschau.png", params={"jahr": "2026"})
    assert preview.status_code == 200 and preview.content[:8] == b"\x89PNG\r\n\x1a\n"
    # Ohne Geld auf Wunsch - etwa für einen Aushang.
    without = pdf_text((await flow.get(f"{REPORT}/pdf", params={"jahr": "2026", "finanzen": "0"})).content)
    assert "Einnahmen und Ausgaben" not in without and "1.270,25 €" not in without
    # Die Redaktion bekommt denselben Rückblick, aber nie Geldbeträge - auch nicht mit ``finanzen=1``.
    await vorstand(flow, "content")
    assert (await flow.get(REPORT, params={"jahr": "2026"})).json()["finance_pdf"] is False
    editor = pdf_text((await flow.get(f"{REPORT}/pdf", params={"jahr": "2026", "finanzen": "1"})).content)
    assert "Das Vereinsjahr 2026" in editor and "HELFERSTUNDEN" in editor
    assert "Einnahmen und Ausgaben" not in editor and "€" not in editor
    # Die öffentliche Seite: ohne Geld.
    flow.act_as(board)
    assert (await flow.put(f"{REPORT}/einstellungen?jahr=2026", json={"public": True})).status_code == 200
    flow.act_as(None)
    public = await flow.get("/api/vereinsjahr/2026")
    assert public.status_code == 200 and "€" not in public.text and "finance" not in public.text


@pytest.mark.asyncio
async def test_report_without_dolibarr_has_no_money_section(flow):
    """Ohne Dolibarr fehlt der Geld-Abschnitt im PDF ganz - keine Nullen, die nach einem echten Ergebnis aussehen. Den Grund
    nennt das Dashboard."""
    await seed(flow)
    await vorstand(flow)
    response = await flow.get(f"{REPORT}/pdf", params={"jahr": "2026"})
    assert response.status_code == 200, response.text
    text = pdf_text(response.content)
    assert "Das Vereinsjahr 2026" in text and "Einnahmen und Ausgaben" not in text and "€" not in text
    assert "Dolibarr ist nicht verbunden" in (await flow.get(URL)).json()["finance"]["text"]


@pytest.mark.asyncio
async def test_bad_year_is_rejected(flow):
    await vorstand(flow)
    for value in ("abc", "2014", "2027"):
        assert (await flow.get(URL, params={"jahr": value})).status_code == 422, value


@pytest.mark.asyncio
async def test_active_members_count_only_in_their_member_years(flow):
    """„Aktiv dabei“ zählt nur, wer in dem Jahr Mitglied war: Gast-Besuche vor dem Eintritt oder nach dem Austritt zählen nicht.
    Ruhende Mitglieder sind keine Ehemaligen, und ein Austritt in der Zukunft zählt erst ab dann."""
    db = flow.db
    await db.memberships.insert_many([
        {"id": "m-late", "user_id": "mu-late", "member_status": "active", "member_since": "2026-02-01"},
        {"id": "m-gone", "user_id": "mu-gone", "member_status": "former", "member_since": "2022-01-01",
         "dolibarr": {"membership_ends": "2024-06-30"}},
        {"id": "m-rest", "user_id": "mu-rest", "member_status": "inactive", "member_since": "2023-03-01"},
        {"id": "m-soon", "user_id": "mu-soon", "member_status": "former", "member_since": "2022-01-01",
         "dolibarr": {"membership_ends": "2027-01-31"}},
        {"id": "m-nostart", "user_id": "mu-nostart", "member_status": "former", "dolibarr": {"membership_ends": "2025-03-31"}},
    ])
    await db.events.insert_many([
        {"id": "e24", "name": "LAN 24", "status": "published", "start_date": "2024-09-07T14:00:00+02:00"},
        {"id": "e25", "name": "LAN 25", "status": "published", "start_date": "2025-09-06T14:00:00+02:00"},
        {"id": "e26", "name": "LAN 26", "status": "published", "start_date": "2026-09-05T14:00:00+02:00"},
    ])
    await db.event_registrations.insert_many(
        [{"id": f"r-{user}-{event}", "user_id": user, "event_id": event, "status": "checked_in"}
         for user in ("mu-late", "mu-gone", "mu-rest", "mu-soon") for event in ("e24", "e25", "e26")])
    await vorstand(flow)
    body = (await flow.get(URL, params={"jahr": "2026"})).json()
    trend = {row["year"]: row for row in body["trend"]}
    # 2024: Ausgetretene (bis Juni), Ruhende, Gekündigte - die Spätere war noch Gast.
    assert trend[2024]["active_members"] == 3
    # 2025: Ruhende und Gekündigte; die Ausgetretene kam nur noch als Gast.
    assert trend[2025]["active_members"] == 2
    # 2026: dazu die Neue.
    assert trend[2026]["active_members"] == 3
    # Stand am Jahresende: Ruhende und Gekündigte (bis Ende Jänner bezahlt) zählen mit.
    assert (trend[2023]["total"], trend[2024]["total"], trend[2026]["total"]) == (3, 2, 3)
    assert (trend[2024]["left"], trend[2026]["left"]) == (1, 0)
    # Keine Ehemalige ohne Austrittsdatum; die ohne Eintrittsdatum steht im Hinweis, statt still zu fehlen.
    assert (body["unknown_exit"], body["unknown_since"]) == (0, 1)


class _LinkClient:
    """Antwortet auf die Nachfrage nach Verknüpfungen der Reihe nach mit den gegebenen Antworten (Ausnahme = gescheitert)."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = 0

    async def bank_line_links(self, account_id, line_id):
        self.calls += 1
        answer = self.answers.pop(0) if self.answers else []
        if isinstance(answer, Exception):
            raise answer
        return answer


def _pairs(count: int) -> list[tuple[dict, dict]]:
    return [({"id": str(10 + i), "account": "1", "cents": -100}, {"id": str(500 + i), "account": "2", "cents": 100})
            for i in range(count)]


@pytest.mark.asyncio
async def test_a_failed_link_check_counts_as_transfer_and_stops_asking():
    """Scheitert eine Nachfrage (5xx, Zeitüberschreitung), gilt das Paar als Umbuchung - lieber zu wenig als doppelt gezählt -,
    und der Abruf fragt nicht weiter nach."""
    failed = dolibarr_client.DolibarrError("unavailable", 503)
    client = _LinkClient([[], failed, []])
    confirmed = await board_dashboard.confirmed_transfers(client, _pairs(4))
    assert [out["id"] for out, _ in confirmed] == ["11", "12", "13"]
    assert client.calls == 2


@pytest.mark.asyncio
async def test_more_pairs_than_link_checks_count_as_transfers(monkeypatch):
    monkeypatch.setattr(board_dashboard, "LINK_CHECKS_MAX", 2)
    client = _LinkClient([[], []])
    confirmed = await board_dashboard.confirmed_transfers(client, _pairs(5))
    assert [out["id"] for out, _ in confirmed] == ["12", "13", "14"]
    assert client.calls == 2


@pytest.mark.asyncio
async def test_foreign_currency_accounts_do_not_count(flow, fake):
    await connect(flow)
    bank(fake)
    fake.bank_accounts.append({"id": 3, "ref": "USD", "label": "Dollar", "currency_code": "USD", "clos": "0"})
    fake.bank_lines[3] = [line("2026-02-02", "999.00", "LIQ", account=3)]
    await vorstand(flow)
    finance = (await flow.get(URL, params={"jahr": "2026"})).json()["finance"]
    assert finance["status"] == "ok", finance
    assert {row["year"]: row for row in finance["years"]}[2026]["income"] == 127025
    assert finance["text"] == "1 Konto in fremder Währung zählt nicht mit."
