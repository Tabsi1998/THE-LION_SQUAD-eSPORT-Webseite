"""News-Entwurf (#1668, Schritt 2): die Grafiken - feste Beispieldaten, Randfälle, gleiche Daten gleiches Bild."""
import io
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from PIL import Image  # noqa: E402

from services import news_report_images as images  # noqa: E402
from services import news_report_text as text  # noqa: E402

LENA = {"name": "Probe Lena", "rank": 3, "of": 37, "points": 397, "podiums": 2, "rounds_played": 22, "rounds_total": 23,
        "rounds_word": "Rennen", "retirements": 0, "team_name": "Probe Team", "previous_rank": 16, "previous_season": "2025 / 2"}
FACTS = {
    "kind": "series", "source_id": "s-1", "name": "Probe Racing 2026", "club_name": "Probe Verein",
    "podium": [{"rank": 1, "name": "Fremd Eins", "detail": "577 Punkte"}, {"rank": 2, "name": "Fremd Zwei", "detail": "564 Punkte"},
               {"rank": 3, "name": "Probe Lena", "detail": "397 Punkte", "member": True}],
    "spotlight": LENA,
    "table": {"title": "Gesamtwertung", "rows": [{"cells": [f"{n}.", {"text": f"Fahrer {n}", "href": None}, str(400 - n)],
                                                  "member": n in (3, 18)} for n in range(1, 19)]},
}


def _size(data: bytes) -> tuple[int, int]:
    return Image.open(io.BytesIO(data)).size


def test_every_graphic_is_a_png_in_share_size():
    drawn = images.draw_everything(FACTS)
    assert set(drawn) == {"podium", "member", "table"}
    assert _size(drawn["podium"]) == images.WIDE and _size(drawn["member"]) == images.WIDE
    width, height = _size(drawn["table"])
    assert width == images.WIDE[0] and height > 600, "die ersten zwölf, die Lücke und das Mitglied auf Platz 18"


def test_same_data_same_picture():
    assert images.draw_podium(FACTS) == images.draw_podium(FACTS)


def test_missing_data_means_no_graphic():
    assert images.draw_everything({**FACTS, "podium": [], "spotlight": None, "table": None}) == {}
    assert images.draw_member_card({**FACTS, "spotlight": {"name": "Ohne Platz"}}) is None
    only_two = images.draw_podium({**FACTS, "podium": FACTS["podium"][:2]})
    assert only_two and _size(only_two) == images.WIDE


def test_long_and_odd_names_do_not_break_the_drawing():
    weird = "Ein_sehr_langer_Gamertag_mit_Überlänge_und_Emoji_🦁_" * 3
    facts = {**FACTS, "name": weird, "podium": [{"rank": 1, "name": weird, "member": True}],
             "spotlight": {**LENA, "name": weird, "team_name": weird}}
    assert all(images.draw_everything(facts).values())


def test_only_own_uploads_become_pictures_in_the_text():
    assert text._image("/api/static/uploads/abc.png", "Podest") == ["![Podest](/api/static/uploads/abc.png)", ""]
    for bad in ("https://evil.example/x.png", "/api/static/uploads/a b.png", "/api/static/uploads/a).png", None):
        assert text._image(bad, "x") == [], bad
