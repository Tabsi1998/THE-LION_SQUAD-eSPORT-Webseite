"""Vereinsjahr in Zahlen (#1959): Rückblick für die Generalversammlung. Nur Summen, keine Personen; leere Abschnitte fehlen;
PDF, Beamer (dasselbe Dokument) und öffentliche Seite zeigen dieselben Abschnitte. Die Uhr steht fest (16.12.2026).
Erfundene Daten, keine echten Personen."""
import pathlib
import sys
from datetime import date, datetime, timezone

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import pdf_catalog  # noqa: E402
import pdf_service  # noqa: E402
from flow_harness import make_flow  # noqa: E402
from services import club_year, print_render, sponsor_report  # noqa: E402

fitz = pytest.importorskip("pymupdf", reason="pymupdf liest die erzeugten PDFs")

NOW = datetime(2026, 12, 16, 10, 0, tzinfo=timezone.utc)
TODAY = date(2026, 12, 16)
URL = "/api/admin/vereinsjahr"


@pytest_asyncio.fixture
async def flow(monkeypatch):
    monkeypatch.setattr(sponsor_report, "now_moment", lambda: NOW)
    monkeypatch.setattr(club_year, "now_moment", lambda: NOW)
    monkeypatch.setattr(club_year, "today", lambda: TODAY)
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


def pdf_text(data: bytes) -> str:
    return " ".join("\n".join(page.get_text() for page in fitz.open(stream=data, filetype="pdf")).split())


async def editor(flow, area: str = "club"):
    user = await flow.add_user(role="player", name="vorstand")
    user["areas"] = [area]
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"areas": [area]}})
    flow.act_as(user)
    return user


async def seed(flow):
    db = flow.db
    await db.memberships.insert_many(
        [{"id": f"m{i}", "user_id": f"mu{i}", "member_status": "active", "member_since": "2019-05-01"} for i in range(10)]
        + [{"id": "m-new1", "slug": "m-new1", "user_id": "u-m-new1", "member_status": "active", "member_since": "2026-03-01"},
           {"id": "m-new2", "slug": "m-new2", "user_id": "u-m-new2", "member_status": "former", "member_since": "2026"},          # ausgetreten, aber 2026 eingetreten
           {"id": "m-pending", "slug": "m-pending", "user_id": "u-m-pending", "member_status": "pending", "member_since": "2026-06-01"},  # Antrag zählt nicht
           {"id": "m-honor", "slug": "m-honor", "user_id": "u-m-honor", "member_status": "honorary", "member_since": "2015-01-01"}])
    await db.events.insert_many([
        {"id": "e1", "slug": "e1", "name": "Probe-LAN", "status": "published", "visibility": "public", "start_date": "2026-03-07T14:00:00+01:00"},
        {"id": "e2", "slug": "e2", "name": "Alt-LAN", "status": "published", "start_date": "2025-05-10T14:00:00+02:00"},       # anderes Jahr
        {"id": "e-intern", "slug": "e-intern", "name": "Intern", "status": "published", "visibility": "members", "start_date": "2026-04-01T10:00:00+02:00"},
        {"id": "e-future", "slug": "e-future", "name": "Zukunft", "status": "published", "start_date": "2026-12-28T10:00:00+01:00"},
    ])
    await db.event_registrations.insert_many([
        {"id": "r1", "user_id": "ru-r1", "event_id": "e1", "status": "checked_in", "companion_count": 2},
        {"id": "r2", "user_id": "ru-r2", "event_id": "e1", "status": "checked_in"},
        {"id": "r3", "user_id": "ru-r3", "event_id": "e1", "status": "registered"},
        {"id": "r4", "user_id": "ru-r4", "event_id": "e2", "status": "checked_in"},
    ])
    await db.tournaments.insert_many([
        {"id": "t1", "slug": "t1", "title": "Probe-Cup", "status": "completed", "start_date": "2026-05-02T12:00:00+02:00", "league_context": None},
        {"id": "t-liga", "slug": "t-liga", "title": "Liga", "status": "completed", "start_date": "2026-07-03T12:00:00+02:00",
         "league_context": {"league_id": "l1"}},
    ])
    await db.tournament_registrations.insert_many([
        {"id": "tr1", "user_id": "ru-tr1", "tournament_id": "t1", "status": "approved"},
        {"id": "tr2", "user_id": "ru-tr2", "tournament_id": "t1", "status": "approved"},
        {"id": "tr3", "user_id": "ru-tr3", "tournament_id": "t1", "status": "withdrawn"},
    ])
    await db.f1_challenges.insert_many([{"id": "c1", "slug": "c1", "title": "Fast Lap 2026", "status": "active"},
                                        {"id": "c-draft", "slug": "c-draft", "title": "Entwurf", "status": "draft"}])
    await db.f1_tracks.insert_many([{"id": "k1", "slug": "k1", "challenge_id": "c1", "name": "Probe-Ring"},
                                    {"id": "k2", "slug": "k2", "challenge_id": "c1", "name": "Musterkurs"},
                                    {"id": "k3", "slug": "k3", "challenge_id": "c-draft", "name": "Geheim"}])
    await db.f1_lap_times.insert_many([
        {"id": "l1", "slug": "l1", "challenge_id": "c1", "track_id": "k1", "user_id": "u-a", "time_ms": 81_500, "created_at": "2026-04-01T10:00:00+00:00"},
        {"id": "l2", "slug": "l2", "challenge_id": "c1", "track_id": "k1", "user_id": "u-b", "time_ms": 80_000, "penalty_seconds": 2,
         "created_at": "2026-04-01T11:00:00+00:00"},                                          # 82,000 mit Strafe
        {"id": "l3", "slug": "l3", "challenge_id": "c1", "track_id": "k2", "guest_id": "g1", "user_id": None, "time_ms": 92_001,
         "created_at": "2026-05-01T10:00:00+00:00"},
        {"id": "l4", "slug": "l4", "challenge_id": "c1", "track_id": "k1", "user_id": "u-c", "time_ms": 70_000, "is_invalid": True,
         "created_at": "2026-04-02T10:00:00+00:00"},                                          # ungültig
        {"id": "l5", "slug": "l5", "challenge_id": "c1", "track_id": "k1", "user_id": "u-c", "time_ms": 60_000, "created_at": "2025-04-02T10:00:00+00:00"},
        {"id": "l6", "slug": "l6", "challenge_id": "c-draft", "track_id": "k3", "user_id": "u-a", "time_ms": 50_000,
         "created_at": "2026-04-02T10:00:00+00:00"},                                          # Entwurf
    ])
    await db.references.insert_many([
        {"id": "ref1", "slug": "ref1", "start_date": "2026-04-01", "entries": [{"placement": 1}, {"placement": 3}, {"placement": 9}]},
        {"id": "ref2", "slug": "ref2", "start_date": "2026-05-01", "visibility": "members", "entries": [{"placement": 1}]},
    ])
    await db.gallery_albums.insert_many([
        {"id": "a1", "slug": "a1", "title": "Probe-LAN Bilder", "published": True, "visibility": "public", "taken_at": "2026-03-07T15:00:00+00:00"},
        {"id": "a2", "slug": "a2", "title": "Intern", "published": True, "visibility": "members", "taken_at": "2026-03-07T15:00:00+00:00"},
        {"id": "a3", "slug": "a3", "title": "Entwurf", "published": False, "taken_at": "2026-03-07T15:00:00+00:00"},
    ])
    await db.gallery_photos.insert_many([{"id": f"p{i}", "album_id": "a1"} for i in range(4)] + [{"id": "p-x", "slug": "p-x", "album_id": "a2"}])
    await db.sponsors.insert_many([{"id": "s1", "slug": "s1", "name": "Probe GmbH"}, {"id": "s2", "slug": "s2", "name": "Muster AG"},
                                   {"id": "s3", "slug": "s3", "name": "Alt KG", "is_active": False}])
    await db.sponsor_reach_daily.insert_many([
        {"sponsor_id": "s1", "day": "2026-02-01", "kind": "view", "source": "sponsors-page", "count": 900},
        {"sponsor_id": "s2", "day": "2026-03-01", "kind": "click", "source": "event", "count": 50},
        {"sponsor_id": "s1", "day": "2025-12-31", "kind": "view", "source": "event", "count": 7000},
    ])
    await db.duty_shifts.insert_many([
        {"id": "d1", "slug": "d1", "event_id": "e1", "published": {"user_id": "u-a", "kind": "duty"}},
        {"id": "d2", "slug": "d2", "event_id": "e1", "published": {"user_id": "u-a", "kind": "duty"}},
        {"id": "d3", "slug": "d3", "event_id": "e1", "published": {"user_id": "u-b", "kind": "duty"}},
        {"id": "d4", "slug": "d4", "event_id": "e1", "published": {"user_id": "u-b", "kind": "pause"}},   # Pause ist keine Schicht
        {"id": "d5", "slug": "d5", "event_id": "e1", "published": None, "user_id": "u-c"},                # nicht veröffentlicht
        {"id": "d6", "slug": "d6", "event_id": "e2", "published": {"user_id": "u-c", "kind": "duty"}},    # anderes Jahr
    ])


def tiles(doc: dict, key: str) -> dict:
    section = next(row for row in doc["sections"] if row["key"] == key)
    return {tile["label"]: tile["value"] for tile in section["tiles"]}


def test_year_choice_and_range():
    assert club_year.parse_year(None, now=TODAY) == 2026
    assert club_year.parse_year("2025", now=TODAY) == 2025
    for bad in ("2027", "1999", "zwanzig"):
        with pytest.raises(club_year.YearError):
            club_year.parse_year(bad, now=TODAY)
    assert club_year.year_range(2026, now=TODAY) == (date(2026, 1, 1), TODAY)
    assert club_year.year_range(2025, now=TODAY) == (date(2025, 1, 1), date(2025, 12, 31))


def test_settings_keep_only_known_sections_and_paragraphs():
    clean = club_year.clean_settings({"intro": "  Erster   Absatz \r\n\n Zweiter ", "hidden": ["fastlap", "gibtsnicht"], "public": 1})
    assert clean == {"intro": "Erster Absatz\nZweiter", "hidden": ["fastlap"], "public": True}


@pytest.mark.asyncio
async def test_only_club_or_content(flow):
    for role in ("player", "tournament_admin"):
        flow.act_as(await flow.add_user(role=role))
        assert (await flow.get(URL)).status_code == 403, role
        assert (await flow.get(f"{URL}/pdf")).status_code == 403, role
        assert (await flow.put(f"{URL}/einstellungen", json={})).status_code == 403, role
    await editor(flow, "content")
    assert (await flow.get(URL)).status_code == 200
    await editor(flow, "club")
    assert (await flow.get(URL)).status_code == 200
    flow.act_as(None)
    assert (await flow.get(URL)).status_code == 401


@pytest.mark.asyncio
async def test_numbers_of_the_year_are_only_sums(flow):
    await seed(flow)
    await editor(flow)
    response = await flow.get(f"{URL}?jahr=2026")
    assert response.status_code == 200, response.text
    body = response.json()
    doc = body["document"]
    assert doc["title"] == "Das Vereinsjahr 2026" and doc["running"] is True
    assert tiles(doc, "members") == {"Neue Mitglieder": 2, "Mitglieder": 12, "Ehrenmitglieder": 1}
    # e1 (öffentlich, begonnen) + t1 (ohne Liga); vor Ort 3 + 1 Plätze; zwei Anmeldungen, die zurückgezogene nicht.
    assert tiles(doc, "events") == {"Events": 1, "Turniere": 1, "Teilnehmer vor Ort": 4, "Turnier-Anmeldungen": 2}
    events = next(row for row in doc["sections"] if row["key"] == "events")
    assert [(row["label"], row["text"]) for row in events["rows"]] == [("Probe-LAN", "4 vor Ort"), ("Probe-Cup", "2 Anmeldungen")]
    fast = next(row for row in doc["sections"] if row["key"] == "fastlap")
    assert tiles(doc, "fastlap") == {"Gewertete Runden": 3, "Fahrerinnen und Fahrer": 3, "Strecken": 2}
    assert [(row["label"], row["text"]) for row in fast["rows"]] == [("Musterkurs", "1:32.001"), ("Probe-Ring", "1:21.500")]
    assert tiles(doc, "honours") == {"Sieg": 1, "Podestplätze": 2, "Teilnahmen": 3}
    assert tiles(doc, "gallery") == {"Album": 1, "Fotos": 4}
    sponsors = next(row for row in doc["sections"] if row["key"] == "sponsors")
    assert tiles(doc, "sponsors") == {"Sponsoren und Partner": 2, "Logo-Einblendungen": 900, "Klicks auf Sponsoren": 50}
    assert sponsors["names"] == ["Muster AG", "Probe GmbH"]
    assert tiles(doc, "helpers") == {"Schichten": 3, "Helferinnen und Helfer": 2, "Events mit Dienstplan": 1}
    # Keine Kennung einer Person im ganzen Dokument.
    flat = str(doc)
    for marker in ("u-a", "u-b", "u-c", "g1", "user_id"):
        assert marker not in flat, marker
    assert {row["key"]: row["available"] for row in body["sections"]} == {key: True for key in club_year.SECTIONS}


@pytest.mark.asyncio
async def test_helper_hours_count_only_done_duties_of_the_year(flow):
    """Helferstunden (#1694): geleistete Minuten nach dem Tag des Dienstes - Pause, nicht erschienen, entfernt und andere Jahre
    zählen nicht. Für den Jahresbericht reicht das auch ohne veröffentlichten Dienstplan."""
    await flow.db.duty_shifts.insert_many([
        {"id": "h1", "user_id": "u-a", "kind": "duty", "start_at": "2026-03-07T13:00:00+00:00", "done_state": "done", "done_minutes": 150},
        {"id": "h2", "user_id": "u-b", "kind": "duty", "start_at": "2026-03-07T13:00:00+00:00", "done_state": "done", "done_minutes": 90},
        {"id": "h3", "user_id": "u-b", "kind": "break", "start_at": "2026-03-07T15:00:00+00:00", "done_state": "done", "done_minutes": 30},
        {"id": "h4", "user_id": "u-c", "kind": "duty", "start_at": "2026-03-07T13:00:00+00:00", "done_state": "no_show", "done_minutes": 0},
        {"id": "h5", "user_id": "u-c", "kind": "duty", "start_at": "2026-03-07T13:00:00+00:00", "done_state": "done", "done_minutes": 600,
         "removed": True},
        {"id": "h6", "user_id": "u-a", "kind": "duty", "start_at": "2025-12-31T23:30:00+00:00", "done_state": "done", "done_minutes": 60},  # Wien: 1.1.2026, 0:30
        {"id": "h7", "user_id": "u-a", "kind": "duty", "start_at": "2025-06-01T10:00:00+00:00", "done_state": "done", "done_minutes": 600},
    ])
    await editor(flow, "content")
    doc = (await flow.get(f"{URL}?jahr=2026")).json()["document"]
    assert tiles(doc, "helpers") == {"Helferstunden": 5}
    assert "€" not in str(doc)


@pytest.mark.asyncio
async def test_empty_sections_do_not_appear(flow):
    await editor(flow)
    body = (await flow.get(f"{URL}?jahr=2025")).json()
    assert body["document"]["sections"] == []
    assert not any(row["available"] for row in body["sections"])
    pdf = await flow.get(f"{URL}/pdf?jahr=2025")
    assert pdf.status_code == 200, pdf.text
    text = pdf_text(pdf.content)
    assert "Das Vereinsjahr 2025" in text and "noch keine Zahlen" in text
    assert "Fast-Lap" not in text and "Mitglieder" not in text


@pytest.mark.asyncio
async def test_settings_hide_sections_and_are_per_year(flow):
    await seed(flow)
    await editor(flow)
    saved = await flow.put(f"{URL}/einstellungen?jahr=2026", json={"intro": "Danke für 2026.", "hidden": ["fastlap", "helpers"], "public": True})
    assert saved.status_code == 200, saved.text
    stored = await flow.db.settings.find_one({"id": "vereinsjahr-2026"}, {"_id": 0})
    assert stored["hidden"] == ["fastlap", "helpers"] and "sections" not in stored  # gespeichert wird nur die Auswahl
    doc = (await flow.get(f"{URL}?jahr=2026")).json()["document"]
    assert doc["intro"] == "Danke für 2026."
    assert [row["key"] for row in doc["sections"]] == ["members", "events", "honours", "gallery", "sponsors"]
    other = (await flow.get(f"{URL}?jahr=2025")).json()
    assert other["settings"] == {"intro": "", "hidden": [], "public": False}


@pytest.mark.asyncio
async def test_pdf_and_public_page_show_the_same_sections(flow):
    """Abnahme: PDF, Beamer (dasselbe Dokument wie die Verwaltung) und öffentliche Seite stimmen überein."""
    await seed(flow)
    user = await editor(flow)
    flow.act_as(None)
    assert (await flow.get("/api/vereinsjahr/2026")).status_code == 404       # nicht freigegeben
    flow.act_as(user)
    assert (await flow.put(f"{URL}/einstellungen?jahr=2026", json={"hidden": ["gallery"], "public": True})).status_code == 200
    admin_doc = (await flow.get(f"{URL}?jahr=2026")).json()["document"]
    response = await flow.get(f"{URL}/pdf?jahr=2026")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["x-report-filename"] == "vereinsjahr-2026.pdf"
    text = pdf_text(response.content)
    for section in admin_doc["sections"]:
        assert section["title"] in text, section["title"]
    assert "Highlights aus der Galerie" not in text
    assert "Muster AG" in text and "1:21.500" in text
    flow.act_as(None)
    public = await flow.get("/api/vereinsjahr/2026")
    assert public.status_code == 200, public.text
    public_doc = public.json()["document"]
    assert public_doc["sections"] == admin_doc["sections"]
    assert "filename" not in public_doc
    assert (await flow.get("/api/vereinsjahr/2025")).status_code == 404
    assert (await flow.get("/api/vereinsjahr/2099")).status_code == 404
    flow.act_as(user)
    preview = await flow.get(f"{URL}/vorschau.png?jahr=2026")
    assert preview.status_code == 200 and preview.content[:8] == b"\x89PNG\r\n\x1a\n"


@pytest.mark.asyncio
async def test_bad_year_is_rejected(flow):
    await editor(flow)
    assert (await flow.get(f"{URL}?jahr=2027")).status_code == 422
    assert (await flow.get(f"{URL}?jahr=abcd")).status_code == 422


def test_full_review_breaks_over_pages_without_losing_sections():
    doc = pdf_catalog.club_year_doc("voll")
    pdf = pdf_service.pdf_club_year(doc)
    text = pdf_text(pdf)
    assert print_render.page_count(pdf) >= 1
    for section in doc["sections"]:
        assert section["title"] in text, section["title"]
    assert len(doc["sections"]) == len(club_year.SECTIONS)


def test_very_long_labels_are_cut_in_the_column_not_into_the_neighbour():
    doc = pdf_catalog.club_year_doc("voll")
    long_label = "Gigantisches Probe-Turnier mit einem unmöglich langen Namen " * 4
    section = next(s for s in doc["sections"] if s.get("rows"))
    section["rows"][0] = {**section["rows"][0], "label": long_label, "note": "01.03.2026", "text": "90 vor Ort"}
    pdf = pdf_service.pdf_club_year(doc)
    text = pdf_text(pdf)
    assert "…" in text
    assert long_label not in text
    assert "01.03.2026" in text and "90 vor Ort" in text
