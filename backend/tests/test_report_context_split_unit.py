"""Anhang der App in Meldungen lesen (#1403) - ohne regulären Ausdruck, auch bei präpariertem Text schnell."""
import time

from services.report_context import split_details


def test_quoted_message_is_split_off():
    text = "Beleidigt mich\n\nGemeldete Nachricht (m-1): „Du bist schlecht“\n"
    assert split_details(text) == ("Beleidigt mich", "m-1", "Du bist schlecht")


def test_empty_quote_has_no_text():
    assert split_details("Gemeldete Nachricht (m-1): „ “") == ("", "m-1", None)


def test_bare_message_id():
    assert split_details("Spam\nGemeldete Nachricht: m-2  ") == ("Spam", "m-2", None)


def test_quote_containing_the_marker_keeps_the_first_marker():
    text = "a Gemeldete Nachricht (m1): „b Gemeldete Nachricht (m2): „c“"
    assert split_details(text) == ("a", "m1", "b Gemeldete Nachricht (m2): „c")


def test_invalid_ids_are_not_split():
    for text in ("Gemeldete Nachricht (m 1): „a“", "Gemeldete Nachricht (): „a“",
                 "Gemeldete Nachricht (m(1): „a“", "Gemeldete Nachricht (m1): „a“ danach", "Gemeldete Nachricht: m 1"):
        assert split_details(text) == (text, None, None)


def test_no_details():
    assert split_details(None) == ("", None, None)


def test_crafted_text_stays_fast():
    crafted = "Gemeldete Nachricht (!): „" + " " * 200_000 + "Gemeldete Nachricht (!): „a" * 20_000
    started = time.perf_counter()
    split_details(crafted)
    split_details(" " * 300_000 + "x")
    assert time.perf_counter() - started < 1.0
