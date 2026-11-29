"""Werte sicher ins Protokoll (#1408): ein Wert von außen bleibt Teil einer einzigen Protokollzeile."""
import logging

from services.log_safe import log_safe


def test_line_breaks_become_spaces_so_no_second_line_can_be_faked():
    hostile = "discord\r\n2026-10-08 12:00:00 WARNING [auth] angemeldet\nnoch eine und\x85hier"
    safe = log_safe(hostile)
    assert len(safe.splitlines()) == 1
    assert "\r" not in safe and "\n" not in safe
    assert safe.startswith("discord  2026-10-08")


def test_long_values_are_cut_and_empty_values_stay_empty():
    assert len(log_safe("x" * 5000)) == 200
    assert len(log_safe("x" * 5000, 300)) == 300
    assert log_safe(None) == ""
    assert log_safe(0) == "0"


def test_an_exception_is_logged_with_its_text_in_one_line():
    assert log_safe(ValueError("erste Zeile\nzweite Zeile")) == "erste Zeile zweite Zeile"


def test_the_record_written_by_logging_stays_one_line(caplog):
    logger = logging.getLogger("tls.test.log_safe")
    with caplog.at_level(logging.WARNING, logger="tls.test.log_safe"):
        logger.warning("[test] %s: %s", log_safe("twitch\r\nFAKE"), log_safe(RuntimeError("a\nb"), 300))
    assert [record.getMessage() for record in caplog.records] == ["[test] twitch  FAKE: a b"]


def test_mask_addresses_also_masks_url_encoded_at_signs():
    from services.log_safe import mask_addresses
    for raw in ("paula%40example.test", "paula%2540example.test", "paula%252540example.test", "paula%40EXAMPLE.test"):
        out = mask_addresses(f"an {raw}")
        assert "paula" not in out and "p***@" in out, out

def test_terminal_and_tv_keys_never_reach_the_access_log():
    """Getränke-Strichliste (#2616): der Terminal-Schlüssel darf Striche setzen - im Zugriffsprotokoll nur „***“. Die
    Anzeige-Schlüssel der TV-Tafeln gleich mit; andere Parameter und fremde Adressen bleiben stehen."""
    from services.log_safe import SecretPathFilter, redact_secret_paths

    cases = {
        "GET /api/events/e1/tally/terminal?key=GEHEIM HTTP/1.1": "GET /api/events/e1/tally/terminal?key=*** HTTP/1.1",
        "/api/events/e1/tally/terminal/guests/r:abc?key=GEHEIM": "/api/events/e1/tally/terminal/guests/r:abc?key=***",
        "/api/events/e1/tally/terminal/marks/m1/revoke?key=GEHEIM": "/api/events/e1/tally/terminal/marks/m1/revoke?key=***",
        "/display/event/e1/strichliste?key=GEHEIM&x=1": "/display/event/e1/strichliste?key=***&x=1",
        "/api/events/e1/display?%6Bey=GEHEIM": "/api/events/e1/display?%6Bey=***",
        "/api/tournaments/t1/bracket/display?key=GEHEIM&table=1": "/api/tournaments/t1/bracket/display?key=***&table=1",
        "/api/tournaments/t1/live-queue?key=GEHEIM": "/api/tournaments/t1/live-queue?key=***",
        "/api/stations?event_id=e1&key=GEHEIM": "/api/stations?event_id=e1&key=***",
        "/api/matches/m1/veto?key=GEHEIM": "/api/matches/m1/veto?key=***",
        "/display/bracket/t1/station/s1?key=GEHEIM": "/display/bracket/t1/station/s1?key=***",
    }
    for raw, expected in cases.items():
        assert redact_secret_paths(raw) == expected, raw
    # Nur diese Adressen: anderswo heißt ein Parameter „key“ etwas anderes.
    assert redact_secret_paths("/api/settings?key=theme") == "/api/settings?key=theme"
    record = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s"', ("1.2.3.4", "GET", "/api/events/e1/tally/terminal?key=GEHEIM"), None)
    SecretPathFilter().filter(record)
    assert "GEHEIM" not in record.getMessage()
