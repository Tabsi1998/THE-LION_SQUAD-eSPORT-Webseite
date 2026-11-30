"""Seiten in der Suche (#1237): die feste Liste und ihre Regeln - ohne Datenbank.

Jede Seite hat eine bekannte Stufe, keine führt in die Verwaltung, jede Adresse gibt es in der Website. Die Suche ist
tolerant bei Groß-/Kleinschreibung und Umlauten und sucht nach Wortanfängen.
"""
import pathlib
import re
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from services import site_pages  # noqa: E402
from services.news_categories import NEWS_CATEGORIES, category_label  # noqa: E402

FRONTEND = pathlib.Path(__file__).resolve().parents[2] / "frontend" / "src"
GUEST = {"angemeldet": False, "mitglied": False}
SIGNED_IN = {"angemeldet": True, "mitglied": False}
MEMBER = {"angemeldet": True, "mitglied": True}


def urls(query, access, limit=6):
    return [page["url"] for page in site_pages.search_pages(query, access, limit)]


def test_every_page_has_a_known_audience_and_a_unique_address():
    assert site_pages.PAGES
    assert {page["audience"] for page in site_pages.PAGES} <= set(site_pages.AUDIENCES)
    assert len({page["url"] for page in site_pages.PAGES}) == len(site_pages.PAGES)
    assert len({page["key"] for page in site_pages.PAGES}) == len(site_pages.PAGES)
    for page in site_pages.PAGES:
        assert page["title"] and page["subtitle"] and page["keywords"], page["key"]


def test_no_page_leads_into_the_admin_area():
    for page in site_pages.PAGES:
        assert not page["url"].startswith(("/admin", "/setup", "/display", "/print")), page["url"]


def test_every_address_is_a_route_of_the_website():
    """Inventar: jede Adresse steht als Route in App.jsx - unter /mein-bereich als Gruppe oder Vereinsseite."""
    app = (FRONTEND / "App.jsx").read_text(encoding="utf-8")
    routes = set(re.findall(r'path="([^"]+)"', app))
    verein = set(re.findall(r'\{ k: "([a-z-]+)"', (FRONTEND / "lib" / "meinBereich.js").read_text(encoding="utf-8")))
    for page in site_pages.PAGES:
        path = page["url"].split("#")[0]
        if path == "/mein-bereich":
            assert "BEREICH" in app
        elif path.startswith("/mein-bereich/verein/"):
            assert path.rsplit("/", 1)[1] in verein, path
        elif path.startswith("/mein-bereich/"):
            assert path.removeprefix("/mein-bereich/") in routes, path
        else:
            assert path in routes, path


def test_discord_anchor_exists_on_the_contact_page():
    contact = (FRONTEND / "pages" / "public" / "ContactPage.jsx").read_text(encoding="utf-8")
    assert 'id="discord"' in contact


@pytest.mark.parametrize("query, first", [
    ("Mitgliedsbeitrag", "/membership/join"),
    ("Statuten", "/board"),
    ("Kontakt", "/contact"),
    ("Discord", "/contact#discord"),
    ("Impressum", "/imprint"),
    ("Jahreswertung", "/seasons/current"),
    ("fast lap", "/fastlap"),
])
def test_keywords_find_the_page_first_for_guests(query, first):
    assert urls(query, GUEST)[0] == first


def test_invoices_only_signed_in_guests_get_the_login():
    assert "/mein-bereich/rechnungen" not in urls("Rechnung", GUEST)
    assert urls("Rechnung", GUEST)[0] == "/login"
    assert urls("Rechnung", SIGNED_IN)[0] == "/mein-bereich/rechnungen"
    assert urls("rechnung bezahlen", SIGNED_IN)[0] == "/mein-bereich/rechnungen"
    assert "/login" not in urls("Rechnung", SIGNED_IN)


def test_member_pages_only_for_members():
    member_only = {page["url"] for page in site_pages.PAGES if page["audience"] == "mitglied"}
    for access in (GUEST, SIGNED_IN):
        for query in ("Statuten", "Versammlung", "Helferdienst", "Vorteile", "Mitgliedsbeitrag", "interne news"):
            assert not member_only & set(urls(query, access, 12)), (query, access)
    assert urls("Statuten", MEMBER)[:2] == ["/board", "/mein-bereich/verein/dokumente"]
    assert "/mein-bereich/verein/versammlungen" in urls("Generalversammlung", MEMBER)


def test_members_find_their_membership_instead_of_join():
    assert urls("Mitgliedsbeitrag", MEMBER)[0] == "/mein-bereich/mitgliedschaft"
    assert "/membership/join" not in urls("Mitglied werden", MEMBER, 12)
    assert urls("Mitglied werden", SIGNED_IN)[0] == "/membership/join"


@pytest.mark.parametrize("query", ["Über uns", "ueber uns", "uber uns", "ÜBER UNS", "Über uns"])
def test_umlauts_and_case_do_not_matter(query):
    assert urls(query, GUEST)[0] == "/about"


def test_words_match_from_the_start_only():
    assert urls("tatuten", GUEST) == []
    assert urls("x", GUEST) == []
    assert urls("statu", GUEST)[0] == "/board"
    assert urls("Datenschutzerklarung", GUEST)[0] == "/privacy"


def test_unknown_audience_counts_as_locked():
    assert site_pages.allowed("verwaltung", MEMBER) is False
    assert site_pages.allowed("gast", MEMBER) is False and site_pages.allowed("gast", GUEST) is True
    assert site_pages.allowed("kein_mitglied", SIGNED_IN) is True and site_pages.allowed("kein_mitglied", MEMBER) is False


def test_answers_rank_question_words_over_answer_words():
    questions = [
        {"id": "a", "frage": "Wo finde ich Protokolle?", "antwort": "Unter Statuten und Protokolle."},
        {"id": "b", "frage": "Wo finde ich die Statuten?", "antwort": "Im Mitgliederbereich."},
        {"id": "c", "frage": "Wie sage ich zu?", "antwort": "Mit einem Tipp."},
    ]
    assert [row["id"] for row in site_pages.search_answers("statuten", questions, 3)] == ["b", "a"]


def test_news_category_names_are_german():
    assert category_label("announcement") == "Ankündigung"
    assert category_label("Events") == "Events"
    assert category_label("video") == "Video"
    assert category_label("gaming_night") == "Gaming night"
    assert category_label(None) == ""
    assert {row["k"] for row in NEWS_CATEGORIES} >= {"club", "announcement", "recap"}
