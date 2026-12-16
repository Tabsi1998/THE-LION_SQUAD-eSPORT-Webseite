"""News-Entwurf aus den Daten (#1668): die Textbausteine mit festen Beispieldaten und Randfällen."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from services import news_report_text as text  # noqa: E402
from services.club_name import CLUB_NAME  # noqa: E402


def _facts(**overrides):
    facts = {
        "kind": "tournament", "source_id": "t-1", "name": "Mario Kart Cup", "game": "Mario Kart 8 Deluxe",
        "start": "2026-06-20T10:00:00+00:00", "end": "2026-06-20T18:00:00+00:00", "where": "Sommer-LAN, Innsbruck",
        "count": 12, "count_unit": "people",
        "podium": [{"rank": 1, "name": "Lena", "detail": "3 Siege", "member": True},
                   {"rank": 2, "name": "Noah", "detail": "2 Siege", "member": False},
                   {"rank": 3, "name": "Mia", "detail": None, "member": False}],
        "table": {"title": "Endstand", "columns": ["Platz", "Name", "Siege"], "more": 0, "rows": [
            {"cells": ["1.", "Lena", "3"], "member": True},
            {"cells": ["2.", "Noah", "2"], "member": False},
            {"cells": ["3.", "Mia", "1"], "member": False},
            {"cells": ["4.", "Tom", "0"], "member": True}]},
        "highlights": [{"label": "Meiste Siege", "text": "Lena (3 Siege)"}],
        "members": [{"name": "Lena", "rank": 1, "of": 12, "team": False, "feats": []},
                    {"name": "Tom", "rank": 4, "of": 12, "team": False, "feats": ["1 Sieg"]}],
        "link": "/tournaments/mk",
    }
    return {**facts, **overrides}


def test_a_full_report_has_every_block_in_order():
    out = text.render(_facts())
    body = out["content"]
    assert "Lena" in out["title"] and "Mario Kart Cup" in out["title"]
    assert out["excerpt"] == "Das Turnier „Mario Kart Cup“ ist abgeschlossen. Lena holt den Sieg vor Noah und Mia."
    order = ["## Kurz zusammengefasst", "## Das Podest", "## Besonderheiten", "## Unsere Spieler", "## Endstand"]
    positions = [body.index(heading) for heading in order]
    assert positions == sorted(positions)
    assert "- **Was:** Turnier „Mario Kart Cup“ (Mario Kart 8 Deluxe)" in body
    assert "- **Wann:** Sa 20. Juni 2026" in body, "mit Jahr - ein Bericht wird auch später gelesen"
    assert "- **Wo:** Sommer-LAN, Innsbruck" in body
    assert "- **Dabei:** 12 Spieler" in body
    assert "- **Stand:** abgeschlossen" in body
    assert "- **1. Platz:** Lena – 3 Siege (Vereinsmitglied)" in body
    assert "- **2. Platz:** Noah – 2 Siege" in body and "Noah – 2 Siege (Vereinsmitglied)" not in body
    assert "- **Meiste Siege:** Lena (3 Siege)" in body
    assert "Alle Ergebnisse gibt es auf der [Turnierseite](/tournaments/mk)." in body


def test_members_are_bold_in_the_table_and_praised_in_their_own_block():
    body = text.render(_facts())["content"]
    assert "| **1.** | **Lena** | **3** |" in body
    assert "| 2. | Noah | 2 |" in body
    assert f"Fett: mit Mitgliedern von {CLUB_NAME}." in body
    members = body.split("## Unsere Spieler")[1].split("## Endstand")[0]
    assert "Lena" in members and "Tom" in members and "Noah" not in members
    assert "Platz 4 von 12" in members and "Außerdem: 1 Sieg." in members
    assert any(word in members for word in ("Glückwunsch", "Gratulation"))



def test_a_linked_member_is_bold_inside_the_link_never_around_it():
    """Sternchen um einen Link zeigt die Website in einer Tabellenzelle als Zeichen an (TAB-537) - fett steht in der
    Beschriftung. Der Darstellungstest dazu: ``frontend/src/lib/markdownLite.test.js``."""
    table = {"title": "Endstand", "columns": ["Platz", "Name"], "more": 0, "rows": [
        {"cells": ["1.", {"text": "Lena", "href": "/members/lena"}, ""], "member": True},
        {"cells": ["2.", {"text": "Noah", "href": None}, "5"], "member": False}]}
    body = text.render(_facts(table=table))["content"]
    assert "| **1.** | [**Lena**](/members/lena) | – |" in body
    assert "| 2. | Noah | 5 |" in body
    assert "**[" not in body and ")**" not in body


def test_the_club_name_comes_from_the_branding():
    body = text.render(_facts(club_name="Löwen Testverein"))["content"]
    assert "Von Löwen Testverein waren dabei:" in body or "So lief es für unsere Mitglieder:" in body
    assert "Fett: mit Mitgliedern von Löwen Testverein." in body


def test_only_two_players_and_no_photo():
    facts = _facts(podium=[{"rank": 1, "name": "Lena", "detail": None, "member": False},
                           {"rank": 2, "name": "Noah", "detail": None, "member": False}],
                   count=2, members=[], highlights=[], banner_url=None,
                   table={"title": "Endstand", "columns": ["Platz", "Name"], "more": 0,
                          "rows": [{"cells": ["1.", "Lena"], "member": False}, {"cells": ["2.", "Noah"], "member": False}]})
    out = text.render(facts)
    assert out["excerpt"].endswith("Lena holt den Sieg vor Noah.")
    assert "3. Platz" not in out["content"]
    assert "## Unsere Spieler" not in out["content"] and "## Besonderheiten" not in out["content"]
    assert "Fett:" not in out["content"]
    assert "Dabei waren 2 Spieler." in out["content"]


def test_without_results_there_is_no_winner_and_no_podium():
    out = text.render(_facts(podium=[], table=None, members=[], highlights=[], count=0))
    assert out["title"] == "Rückblick: Mario Kart Cup"
    assert out["excerpt"] == "Das Turnier „Mario Kart Cup“ ist abgeschlossen."
    assert "## Das Podest" not in out["content"] and "## Endstand" not in out["content"]
    assert "Dabei:" not in out["content"]


def test_the_same_data_gives_the_same_text_and_variants_differ_by_source():
    assert text.render(_facts()) == text.render(_facts())
    titles = {text.title(_facts(source_id=f"t-{n}")) for n in range(12)}
    assert len(titles) > 1, "mehrere Fassungen gegen Wiederholung"


def test_names_never_become_markdown():
    facts = _facts(podium=[{"rank": 1, "name": "*Lion|X* [klick](https://evil.example)", "detail": None, "member": False}],
                   table={"title": "Endstand", "columns": ["Platz", "Name"], "more": 0,
                          "rows": [{"cells": ["1.", "a|b"], "member": False}]},
                   members=[], highlights=[])
    out = text.render(facts)
    assert "*Lion" not in out["content"] and "](https://evil.example)" not in out["content"]
    assert "| 1. | a¦b |" in out["content"], "ein Strich im Namen ist keine neue Spalte"
    assert text.plain_name("  Lena \n Lion ") == "Lena Lion"
    assert text.plain_name("") == "Spieler"


def test_praise_follows_the_place_and_names_an_improvement():
    facts = _facts(kind="series", source_id="s-1", count_unit="drivers")
    assert "Podest" in text._praise(facts, {"name": "Lena", "rank": 2, "of": 20})
    middle = text._praise(facts, {"name": "Lena", "rank": 5, "of": 20})
    assert "Platz 5 von 20" in middle
    back = text._praise(facts, {"name": "Lena", "rank": 18, "of": 20})
    assert "Platz 18 von 20" in back and "Mitmachen" in back
    better = text._praise(facts, {"name": "Lena", "rank": 4, "of": 20, "previous_rank": 9})
    assert "Gegenüber der letzten Saison (Platz 9) ist das 5 Plätze besser." in better
    one = text._praise(facts, {"name": "Lena", "rank": 4, "of": 20, "previous_rank": 5})
    assert "ist das ein Platz besser" in one
    worse = text._praise(facts, {"name": "Lena", "rank": 9, "of": 20, "previous_rank": 4})
    assert "letzten Saison" not in worse, "kein Lob für einen Rückschritt"
    feats = text._praise(facts, {"name": "Lena", "rank": 4, "of": 20, "feats": ["2 Pole-Positions", "die schnellste Runde"]})
    assert feats.endswith("Außerdem: 2 Pole-Positions und die schnellste Runde.")


def test_kinds_use_their_own_words():
    fastlap = text.render(_facts(kind="fastlap", count_unit="drivers", link="/fastlap/spa"))
    assert fastlap["excerpt"].startswith("Die Fast Lap „Mario Kart Cup“ ist abgeschlossen.")
    assert "[Fast-Lap-Seite](/fastlap/spa)" in fastlap["content"] and "12 Fahrer" in fastlap["content"]
    series = text.render(_facts(kind="series", count_unit="drivers", link="/references/series/a/b",
                                team_podium=[{"rank": 1, "name": "Lions Racing", "team": True, "member": True}]))
    assert series["excerpt"].startswith("Die Serie „Mario Kart Cup“ ist abgeschlossen.")
    assert "## Das Podest der Teams" in series["content"]
    assert "- **1. Platz:** Lions Racing (mit Vereinsmitgliedern)" in series["content"]


def test_profile_links_only_to_own_member_pages():
    assert text.linked_name("Lena", "/members/lena") == "[Lena](/members/lena)"
    for bad in ("https://evil.example/members/x", "/members/a b", "/members/a)b", "//evil.example", None, ""):
        assert text.linked_name("Lena", bad) == "Lena", bad
    assert text.linked_name("*Lena*", "/members/lena") == "[∗Lena∗](/members/lena)"


def test_racing_member_stats_spotlight_and_awards():
    eins = {"name": "Lena", "href": "/members/lena", "rank": 3, "of": 37, "points": 397, "podiums": 2, "wins": 0,
            "rounds_played": 22, "rounds_total": 23, "rounds_word": "Rennen", "retirements": 0, "team_name": "Probe Team",
            "previous_rank": 16, "previous_season": "2025 / 2", "feats": []}
    zwei = {"name": "Tom", "rank": 14, "of": 37, "points": 144, "rounds_played": 21, "rounds_total": 23,
            "rounds_word": "Rennen", "retirements": 6, "feats": []}
    facts = _facts(kind="series", count_unit="drivers", members=[eins, zwei], spotlight=eins,
                   club_teams=[{"name": "Probe Team", "rank": 3, "of": 12, "points": 625}],
                   awards=[{"title": "Driver of the Season", "name": "Lena", "href": "/members/lena"}, {"title": "Ehrenrunde", "name": ""}])
    body = text.render(facts)["content"]
    assert "[Lena](/members/lena)" in body.split("## ")[0], "das beste Mitglied steht im Einstieg"
    spot = body.split("## Im Blick: Lena")[1].split("## ")[0]
    assert "- **Rennen:** 22 von 23" in spot and "- **Ausfälle:** keine" in spot
    assert "- **Vorsaison:** Platz 16 in 2025 / 2 (+13 Plätze)" in spot
    assert "Gegenüber der Saison 2025 / 2 (Platz 16) ist das 13 Plätze besser." in spot
    assert "Ohne einen einzigen Ausfall." in spot
    assert "- **Driver of the Season:** [Lena](/members/lena)" in body and "- **Ehrenrunde:**" in body
    members = body.split("## Unsere Spieler")[1].split("## ")[0]
    assert "- Tom – Platz 14 von 37 · 144 Punkte · 21 von 23 Rennen · 6 Ausfälle. Danke an Tom fürs Mitmachen!" in members
    assert "Unser Team in der Teamwertung:" in members and "- **Probe Team** – Platz 3 von 12, 625 Punkte" in members


def test_all_races_without_a_retirement_is_said_once():
    member = {"name": "Lena", "rank": 5, "of": 20, "rounds_played": 10, "rounds_total": 10, "rounds_word": "Rennen", "retirements": 0}
    sentence = text._praise(_facts(kind="series"), member)
    assert sentence.endswith("Bei allen 10 Rennen am Start - und ohne einen einzigen Ausfall.")


def test_members_far_down_the_table_stay_in_it():
    from services.news_report_sources import TABLE_LIMIT, _table

    rows = [{"cells": [f"{n}.", f"P{n}"], "member": n == 30} for n in range(1, 38)]
    table = _table("Gesamtwertung", ["Platz", "Name"], rows, keep_members=True)
    assert len(table["rows"]) == TABLE_LIMIT + 1 and table["rows"][-1]["cells"][1] == "P30"
    assert table["more"] == 37 - TABLE_LIMIT - 1
    body = text._table_block(table, "Verein")
    assert "Ausgelassen: 20 Plätze ohne Vereinsmitglied" in "\n".join(body)


def test_account_profiles_link_too_and_mode_and_record_are_shown():
    assert text.linked_name("Lena", "/u/lena") == "[Lena](/u/lena)"
    assert text.linked_name("Lena", "/user/lena") == "Lena"
    member = {"name": "Lena", "href": "/u/lena", "rank": 2, "of": 16, "wins": 3, "losses": 1}
    body = text.render(_facts(mode="Schweizer System", members=[member], spotlight=member))["content"]
    assert "- **Modus:** Schweizer System" in body
    assert "[Lena](/u/lena) – Platz 2 von 16 · 3 Siege, 1 Niederlage." in body
    assert "- **Bilanz:** 3 Siege, 1 Niederlage" in body and "- **Siege:**" not in body
    assert "landet auf Platz 2" in body or "als 2. auf dem Podest" in body, "kein „fährt“ bei Spielen"
