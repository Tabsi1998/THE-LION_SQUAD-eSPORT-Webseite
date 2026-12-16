"""Statistik der Strichliste (#2633): Striche je Wiener Stunde - auch über die Zeitumstellung und über Mitternacht."""
from services.event_tally_stats import _drinks, _hours


def mark(moment, drink="b"):
    return {"created_at": moment, "drink_id": drink, "drink_name": "Bier", "price_cents": 350}


def test_the_doubled_hour_in_october_counts_twice_and_nothing_is_skipped():
    # 25.10.2026: 03:00 Sommerzeit wird 02:00 Winterzeit - die Stunde 02:00 gibt es zweimal.
    rows = _hours([mark("2026-10-25T00:30:00+00:00"), mark("2026-10-25T01:30:00+00:00"), mark("2026-10-25T02:30:00+00:00")], ["b"])
    assert [(row["label"], row["count"], row["day"]) for row in rows] == [("02:00", 1, ""), ("02:00", 1, ""), ("03:00", 1, "")]


def test_the_missing_hour_in_march_is_not_invented():
    # 29.03.2026: 02:00 wird 03:00 - zwischen 01:00 und 03:00 liegt eine einzige Stunde.
    rows = _hours([mark("2026-03-29T00:30:00+00:00"), mark("2026-03-29T01:30:00+00:00")], ["b"])
    assert [row["label"] for row in rows] == ["01:00", "03:00"]


def test_over_midnight_the_label_names_the_day_and_gaps_are_zero():
    rows = _hours([mark("2026-12-31T22:10:00+00:00"), mark("2027-01-01T01:05:00+00:00", "c")], ["b", "c"])
    assert [(row["day"], row["label"], row["count"]) for row in rows] == [
        ("Do 31. Dezember", "23:00", 1), ("Fr 1. Jänner", "00:00", 0), ("Fr 1. Jänner", "01:00", 0), ("Fr 1. Jänner", "02:00", 1)]
    assert rows[-1]["drinks"] == {"b": 0, "c": 1}


def test_very_long_spans_keep_only_hours_with_marks():
    rows = _hours([mark("2026-12-01T18:00:00+00:00"), mark("2026-12-20T18:00:00+00:00")], ["b"])
    assert len(rows) == 2


def test_no_marks_no_hours_and_shares_add_up():
    assert _hours([], []) == []
    drinks = _drinks([mark("2026-12-31T20:00:00+00:00"), mark("2026-12-31T20:01:00+00:00", "c")], {"drinks": [{"id": "c", "name": "Cola"}]})
    assert [(row["name"], row["share"]) for row in drinks] == [("Bier", 50.0), ("Cola", 50.0)]
