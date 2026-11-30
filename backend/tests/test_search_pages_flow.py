"""Suche findet Seiten und Antworten (#1237) - durch die echte Anwendung (flow_harness).

„Mitgliedsbeitrag“, „Statuten“, „Kontakt“, „Discord“ und „Rechnung“ finden die passende Seite als ersten Treffer. Je Rolle
(Gast, angemeldet, Mitglied, Verwaltung): keine Seite, die die Person nicht öffnen darf, nie eine Seite der Verwaltung.
Geschützte FAQ-Antworten nur mit Recht. News zeigen die Kategorie auf Deutsch. Erfundene Daten, keine echten Personen.
"""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from models import now_utc  # noqa: E402
from services import site_pages  # noqa: E402

MEMBER_ONLY = {page["url"] for page in site_pages.PAGES if page["audience"] == "mitglied"}
SIGNED_IN_ONLY = {page["url"] for page in site_pages.PAGES if page["audience"] == "angemeldet"}
QUERIES = ("Mitgliedsbeitrag", "Statuten", "Kontakt", "Discord", "Rechnung", "Versammlung", "Helferdienst", "Vorteile",
           "Konto", "Passwort", "Mitgliedschaft", "Einlass", "Check-in", "Turnier", "Ergebnis")


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def search(flow, query, user=None, limit=5):
    flow.act_as(user)
    response = await flow.get("/api/search", params={"q": query, "limit": limit})
    assert response.status_code == 200, response.text
    return response.json()["items"]


async def member(flow, name="Vereinsmitglied"):
    person = await flow.add_user(role="player", name=name)
    await flow.db.memberships.insert_one({"user_id": person["id"], "member_status": "active"})
    return person


@pytest.mark.parametrize("query, url", [
    ("Mitgliedsbeitrag", "/membership/join"),
    ("Statuten", "/board"),
    ("Kontakt", "/contact"),
    ("Discord", "/contact#discord"),
])
@pytest.mark.asyncio
async def test_guest_finds_the_page_first(flow, query, url):
    items = await search(flow, query)
    assert items[0]["kind"] == "page" and items[0]["url"] == url
    assert items[0]["subtitle"]


@pytest.mark.asyncio
async def test_invoice_page_only_signed_in(flow):
    guest = await search(flow, "Rechnung")
    assert "/mein-bereich/rechnungen" not in [row["url"] for row in guest]
    assert guest[0]["url"] == "/login", "Gäste bekommen den Weg zum Anmelden"
    player = await flow.add_user(role="player", name="Spielerin")
    signed_in = await search(flow, "Rechnung", player)
    assert signed_in[0] == {"kind": "page", "title": "Rechnungen & Unterlagen", "url": "/mein-bereich/rechnungen",
                            "subtitle": "Rechnungen ansehen und bezahlen"}


@pytest.mark.asyncio
async def test_page_hits_come_before_news_with_the_same_word(flow):
    await flow.db.news_posts.insert_one({
        "id": "n-kontakt", "slug": "kontakt-tag", "title": "Kontakt-Tag im Vereinsheim", "content": "Text", "category": "club",
        "visibility": "public", "published": True, "published_at": (now_utc() - timedelta(days=1)).isoformat(),
    })
    items = await search(flow, "Kontakt")
    assert [row["kind"] for row in items][:2] == ["page", "news"]


@pytest.mark.asyncio
async def test_roles_never_see_pages_they_cannot_open(flow):
    player = await flow.add_user(role="player", name="Ohne Verein")
    admin = await flow.add_user(role="club_admin", name="Vorstand Verwaltung")
    for user, forbidden in ((None, MEMBER_ONLY | SIGNED_IN_ONLY), (player, MEMBER_ONLY), (admin, set())):
        for query in QUERIES:
            urls = [row["url"] for row in await search(flow, query, user, limit=12)]
            assert not forbidden & set(urls), (query, user and user["display_name"])
            assert not any(url.startswith("/admin") for url in urls), (query, urls)


@pytest.mark.asyncio
async def test_member_finds_club_pages_and_protected_answers(flow):
    person = await member(flow)
    statutes = await search(flow, "Statuten", person)
    urls = [row["url"] for row in statutes]
    assert urls[:2] == ["/board", "/mein-bereich/verein/dokumente"]
    answers = [row for row in statutes if row["kind"] == "faq"]
    assert answers and answers[0]["url"] == "/faq#frage-vereinsdokumente" and "Statuten" in answers[0]["subtitle"]
    fee = await search(flow, "Mitgliedsbeitrag", person)
    assert fee[0]["url"] == "/mein-bereich/mitgliedschaft"
    assert "/membership/join" not in [row["url"] for row in fee]


@pytest.mark.asyncio
async def test_protected_answers_stay_hidden_without_the_right(flow):
    player = await flow.add_user(role="player", name="Spieler ohne Verein")
    former = await flow.add_user(role="player", name="Früheres Mitglied")
    await flow.db.memberships.insert_one({"user_id": former["id"], "member_status": "former"})
    for user in (None, player, former):
        for query in ("Statuten", "Mitgliedsbeitrag", "Helferdienst", "Check-in", "Cockpit"):
            assert not [row for row in await search(flow, query, user) if row["kind"] == "faq"], (query, user)
    lead = await flow.add_user(role="tournament_admin", name="Turnierleitung")
    cockpit = await search(flow, "Cockpit", lead)
    assert [row["url"] for row in cockpit if row["kind"] == "faq"] == ["/faq#frage-leitung-cockpit"]


@pytest.mark.asyncio
async def test_news_hits_show_the_german_category(flow):
    for slug, category in (("ansage", "announcement"), ("rueckblick", "recap"), ("spieleabend", "gaming_night")):
        await flow.db.news_posts.insert_one({
            "id": f"n-{slug}", "slug": slug, "title": f"Probebeitrag {slug}", "content": "Text", "category": category,
            "visibility": "public", "published": True, "published_at": (now_utc() - timedelta(days=1)).isoformat(),
        })
    items = await search(flow, "Probebeitrag", limit=12)
    subtitles = {row["url"]: row["subtitle"] for row in items if row["kind"] == "news"}
    assert subtitles == {"/news/ansage": "Ankündigung", "/news/rueckblick": "Rückblick", "/news/spieleabend": "Gaming night"}
