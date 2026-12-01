"""Vereinsfarbe an einer Stelle (#2729): services/brand_colors.py und die Stellen, die gespeicherte Werte lesen."""
from services import brand_colors, discord_design, shop_gamertag
from services.brand_colors import BRAND_HEX, BRAND_INT, BRAND_RGB, brand_or_default, is_legacy_brand

OLD = "#29B6E8"


def test_vereinsfarbe_wie_im_logo_in_jeder_form():
    assert BRAND_HEX == "#23AAE1"
    assert BRAND_RGB == (35, 170, 225)
    assert BRAND_INT == int(BRAND_HEX[1:], 16)
    assert brand_colors.LEGACY_BRAND_INT == int(OLD[1:], 16)


def test_alter_standard_wird_erkannt_in_jeder_schreibweise():
    for value in (OLD, OLD.lower(), " 29b6e8 ", 0x29B6E8):
        assert is_legacy_brand(value), value
    for value in (None, "", BRAND_HEX, "#29B6E9", "#FFD700", 0x23AAE1, True, "29B6E8FF"):
        assert not is_legacy_brand(value), value


def test_gespeicherte_akzentfarbe_liest_sich_als_vereinsfarbe_eigene_farbe_bleibt():
    assert brand_or_default(OLD) == BRAND_HEX
    assert brand_or_default(OLD.lower()) == BRAND_HEX
    assert brand_or_default(None) == BRAND_HEX
    assert brand_or_default("") == BRAND_HEX
    assert brand_or_default(None, "#FFD700") == "#FFD700"
    assert brand_or_default("#FF8A3D") == "#FF8A3D"


def test_discord_vorlage_mit_altem_standard_bekommt_die_vereinsfarbe():
    assert discord_design.parse_color(OLD, 0x123456) == BRAND_INT
    assert discord_design.parse_color(0x29B6E8, 0x123456) == BRAND_INT
    assert discord_design.parse_color("#9146FF", 0x123456) == 0x9146FF
    assert discord_design.parse_color("kein Wert", 0x123456) == 0x123456


def test_namensfarbe_im_shop_mit_altem_standard_druckt_in_vereinsfarbe():
    rules = shop_gamertag.clean_rules({"colors": [
        {"key": "vereinsblau", "label": "Vereinsblau", "hex": OLD.lower(), "garment_colors": []},
        {"key": "orange", "label": "Orange", "hex": "#FF8A3D", "garment_colors": []},
    ], "default_color": "vereinsblau"})
    assert [color["hex"] for color in rules["colors"]] == [BRAND_HEX, "#FF8A3D"]
    assert shop_gamertag.default_rules()["colors"][0]["hex"] == BRAND_HEX
