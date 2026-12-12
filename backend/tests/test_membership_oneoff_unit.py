"""Einmaliger Zusatz im Eintrittsjahr (#2957, Vereine #292): „Mitglied werden“ und der Antrag nennen ihn neben dem Beitrag,
damit niemand 75 € liest und 100 € verrechnet bekommt. Ältere Module schicken ihn nicht - dann bleibt alles wie bisher."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from services.dolibarr_applications import public_fee, public_oneoff  # noqa: E402

PAYING = {"id": 2, "label": "Ordentlich", "amount": 75, "currency": "EUR", "subscription_required": True, "duration": {"value": 1, "unit": "y"},
          "prorated": True, "proration": "half_year", "admission_fee": 0, "year_starts_month": 1}


def test_the_shirt_comes_through_with_label_amount_and_proration():
    fee = public_fee({**PAYING, "oneoff": {"label": "  Vereins-T-Shirt\n(einmalig) ", "amount": 25, "prorated": False}})
    assert fee["oneoff"] == {"label": "Vereins-T-Shirt (einmalig)", "amount": 25.0, "prorated": False}
    assert fee["amount"] == 75, "der Zusatz steckt nie im Beitrag"


def test_without_oneoff_from_an_older_module_nothing_changes():
    assert public_fee(PAYING)["oneoff"] is None
    assert public_fee({**PAYING, "oneoff": None})["oneoff"] is None


def test_no_amount_no_oneoff_and_a_missing_label_gets_a_general_one():
    assert public_oneoff({"label": "Shirt", "amount": 0}) is None
    assert public_oneoff({"label": "Shirt", "amount": -5}) is None
    assert public_oneoff({"label": "Shirt", "amount": "kaputt"}) is None
    assert public_oneoff("25") is None
    assert public_oneoff({"label": "", "amount": 25, "prorated": 1}) == {"label": "Einmaliger Zusatz", "amount": 25.0, "prorated": True}
    assert len(public_oneoff({"label": "x" * 500, "amount": 25})["label"]) == 120


def test_a_member_type_without_fee_has_no_oneoff():
    free = {**PAYING, "subscription_required": False, "amount": None, "oneoff": {"label": "Shirt", "amount": 25}}
    assert public_fee(free)["oneoff"] is None
