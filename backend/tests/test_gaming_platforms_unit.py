"""Plattform aus einer Liste (#1282): bekannte Schreibweisen werden zum Namen aus der Liste, Unbekanntes bleibt.

Der Wächter am Ende hält die Liste am Server gleich mit ``PLATFORMS`` im Web (``frontend/src/lib/platforms.js``)."""
import pathlib
import re
import sys

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from models import F1ChallengeCreate, F1ChallengeUpdate, TournamentCreate, TournamentUpdate  # noqa: E402
from services.gaming_platforms import (  # noqa: E402
    LABELS, MAX_LENGTH, MAX_PLATFORMS, PLATFORMS, SHORT, apply_platform, clean_platforms, is_crossplay, known_label,
    platform_label, platform_list, platform_share_text, platform_text,
)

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
    assert doc == {"platform": "Switch 2", "platforms": ["Switch 2"]}
    without = {"title": "Cup"}
    apply_platform(without)
    assert without == {"title": "Cup"}
    empty = {"platform": None}
    apply_platform(empty)
    assert empty == {"platform": None, "platforms": []}


# Crossplay (#2679): alte Texte mit mehreren Plattformen werden beim Lesen zur Liste - ohne Migration.
@pytest.mark.parametrize("raw, items", [
    ("PC / PS5 / Xbox", ["PC", "PlayStation 5", "Xbox Series"]),
    ("PS5, PC", ["PC", "PlayStation 5"]),                     # Reihenfolge der Liste
    ("PS4 und PS5", ["PlayStation 5", "PlayStation 4"]),
    ("PC + Switch 2 + Swich 2", ["PC", "Switch 2"]),          # doppelt fällt weg
    ("Nintendo Switch / Switch 2", ["Switch 2", "Switch"]),
    ("PC · Arcade-Automat", ["PC", "Arcade-Automat"]),        # Freitext bleibt, hinter der Liste
    ("Xbox Series X|S", ["Xbox Series"]),                     # ein Name, kein Trennzeichen
    ("Xbox Series X / S", ["Xbox Series"]),
    ("Arcade / Flipper", ["Arcade / Flipper"]),               # nichts Bekanntes: bleibt ganz
    ("Rock & Roll", ["Rock & Roll"]),
    ("Swich 2", ["Switch 2"]),
    ("Retro-Konsole", ["Retro-Konsole"]),
    ("", []),
    (None, []),
])
def test_platform_list_splits_old_texts(raw, items):
    assert platform_list(raw) == items


def test_apply_platform_builds_the_text_from_the_list():
    old = {"platform": "PC / PS5 / Xbox"}
    apply_platform(old)
    assert old == {"platform": "PC · PlayStation 5 · Xbox Series", "platforms": ["PC", "PlayStation 5", "Xbox Series"]}
    # Die gespeicherte Liste geht vor dem Text.
    stored = {"platform": "PC", "platforms": ["Xbox", "pc", " "]}
    apply_platform(stored)
    assert stored == {"platform": "PC · Xbox Series", "platforms": ["PC", "Xbox Series"]}
    # Eine leere Liste fällt auf den Text zurück.
    fallback = {"platform": "Swich 2", "platforms": []}
    apply_platform(fallback)
    assert fallback["platforms"] == ["Switch 2"]


def test_clean_platforms_orders_and_dedupes():
    assert clean_platforms(["VR", "Arcade", "pc", "PC", "arcade", "", None, "Flipper"]) == ["PC", "VR", "Arcade", "Flipper"]
    assert clean_platforms(None) == []


def test_text_crossplay_and_share_text():
    assert platform_text([]) is None
    assert platform_text(["PC", "PlayStation 5"]) == "PC · PlayStation 5"
    assert is_crossplay(["PC"]) is False and is_crossplay(["PC", "VR"]) is True and is_crossplay(None) is False
    assert platform_share_text([]) is None
    assert platform_share_text(["PlayStation 5"]) == "PlayStation 5"
    assert platform_share_text(["PC", "PlayStation 5", "Xbox Series"]) == "Crossplay: PC, PS5, Xbox Series"


def test_models_take_the_list_and_build_the_text():
    created = TournamentCreate(title="Cup", game_id="g1", platforms=["Xbox", "PC", "PS5", "Arcade-Automat"])
    assert created.platforms == ["PC", "PlayStation 5", "Xbox Series", "Arcade-Automat"]
    assert created.platform == "PC · PlayStation 5 · Xbox Series · Arcade-Automat"
    # Die Liste geht vor dem Text; leer heißt keine Plattform.
    assert TournamentCreate(title="Cup", game_id="g1", platform="VR", platforms=["PC"]).platform == "PC"
    cleared = TournamentUpdate(platforms=[])
    assert cleared.platform is None and {"platform", "platforms"} <= cleared.model_fields_set
    # Nur der Text (ältere Aufrufer): die Liste folgt ihm.
    only_text = TournamentUpdate(platform="PC / PS5")
    assert only_text.platforms == ["PC", "PlayStation 5"] and only_text.platform == "PC · PlayStation 5"
    assert "platforms" in only_text.model_fields_set
    # Ohne beides bleibt alles unberührt.
    untouched = TournamentUpdate(title="Cup")
    assert untouched.platforms is None and not {"platform", "platforms"} & untouched.model_fields_set
    for model in (F1ChallengeCreate(title="Lap", platforms=["PS5", "PC"]), F1ChallengeUpdate(platforms=["PS5", "PC"])):
        assert model.platforms == ["PC", "PlayStation 5"] and model.platform == "PC · PlayStation 5"


def test_list_limits():
    with pytest.raises(ValidationError) as caught:
        TournamentUpdate(platforms=["x" * (MAX_LENGTH + 1)])
    assert "höchstens" in str(caught.value)
    with pytest.raises(ValidationError):
        TournamentCreate(title="Cup", game_id="g1", platforms=[f"Plattform {n}" for n in range(MAX_PLATFORMS + 1)])
    assert len(TournamentUpdate(platforms=[label for label in LABELS] + ["Arcade"]).platforms) == MAX_PLATFORMS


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
    # Kurznamen für mehrere Plattformen in einer Zeile (#2679): dieselben wie ``PLATFORM_SHORT`` im Web.
    short_block = source.split("export const PLATFORM_SHORT", 1)[1].split("};", 1)[0]
    web_short = dict(re.findall(r'"([^"]+)":\s*"([^"]+)"', short_block))
    assert web_short == SHORT
    assert set(SHORT) <= set(LABELS)
