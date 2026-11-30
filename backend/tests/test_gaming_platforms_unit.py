"""Plattform aus einer Liste (#1282): bekannte Schreibweisen werden zum Namen aus der Liste, Unbekanntes bleibt.

Der Wächter am Ende hält die Liste am Server gleich mit ``PLATFORMS`` im Web (``frontend/src/lib/platforms.js``)."""
import pathlib
import re
import sys

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from models import TournamentCreate, TournamentUpdate  # noqa: E402
from services.gaming_platforms import LABELS, MAX_LENGTH, PLATFORMS, apply_platform, known_label, platform_label  # noqa: E402

WEB_LIST = pathlib.Path(__file__).resolve().parents[2] / "frontend" / "src" / "lib" / "platforms.js"


@pytest.mark.parametrize("raw, label", [
    ("Swich 2", "Switch 2"),
    ("Switch 2", "Switch 2"),
    ("Nintendo Switch 2", "Switch 2"),
    ("nintendo-switch2", "Switch 2"),
    ("Switch2", "Switch 2"),
    ("Nintendo Switch", "Switch"),
    ("switch", "Switch"),
    ("PS5", "PlayStation 5"),
    ("Playstation 5", "PlayStation 5"),
    ("Sony PlayStation 4", "PlayStation 4"),
    ("Xbox Series X|S", "Xbox Series"),
    ("Xbox", "Xbox Series"),
    ("XBOX ONE", "Xbox One"),
    ("Xbox_One", "Xbox One"),
    ("  pc ", "PC"),
    ("Windows-PC", "PC"),
    ("Handy", "Mobile"),
    ("Steam_Deck", "Steam Deck"),
    ("vr", "VR"),
])
def test_known_spellings_become_the_list_name(raw, label):
    assert platform_label(raw) == label
    assert known_label(raw) == label


@pytest.mark.parametrize("raw, kept", [
    ("Arcade-Automat", "Arcade-Automat"),
    ("  Retro   Konsole ", "Retro Konsole"),
    ("PC / PS5 / Xbox", "PC / PS5 / Xbox"),   # mehrere Plattformen: bleibt Freitext unter „Andere“
    ("Nintendo", "Nintendo"),                  # nicht eindeutig
])
def test_unknown_text_stays_as_typed(raw, kept):
    assert platform_label(raw) == kept
    assert known_label(raw) is None


@pytest.mark.parametrize("raw", [None, "", "   "])
def test_empty_is_none(raw):
    assert platform_label(raw) is None


def test_every_list_name_reads_as_itself():
    for value, label in PLATFORMS:
        assert platform_label(label) == label
        assert platform_label(value) == label


def test_apply_platform_only_touches_an_existing_key():
    doc = {"platform": "Swich 2"}
    apply_platform(doc)
    assert doc == {"platform": "Switch 2"}
    without = {"title": "Cup"}
    apply_platform(without)
    assert without == {"title": "Cup"}


def test_create_and_update_store_the_list_name():
    created = TournamentCreate(title="Cup", game_id="g1", platform="Nintendo Switch 2")
    assert created.platform == "Switch 2"
    assert TournamentCreate(title="Cup", game_id="g1", platform="Arcade-Automat").platform == "Arcade-Automat"
    assert TournamentCreate(title="Cup", game_id="g1", platform="  ").platform is None
    cleared = TournamentUpdate(platform="")
    assert cleared.platform is None and "platform" in cleared.model_fields_set
    assert TournamentUpdate(platform="ps4").platform == "PlayStation 4"


def test_free_text_has_a_limit():
    assert TournamentUpdate(platform="x" * MAX_LENGTH).platform == "x" * MAX_LENGTH
    with pytest.raises(ValidationError) as caught:
        TournamentCreate(title="Cup", game_id="g1", platform="x" * (MAX_LENGTH + 1))
    assert "höchstens" in str(caught.value)


def test_server_list_matches_the_web_list():
    """Wächter: dieselben Werte und Namen in derselben Reihenfolge wie ``PLATFORMS`` im Web."""
    source = WEB_LIST.read_text(encoding="utf-8")
    block = source.split("export const PLATFORMS", 1)[1].split("];", 1)[0]
    web = re.findall(r'\{\s*value:\s*"([^"]+)",\s*label:\s*"([^"]+)"\s*\}', block)
    assert web == list(PLATFORMS)
    assert LABELS == tuple(label for _value, label in web)
