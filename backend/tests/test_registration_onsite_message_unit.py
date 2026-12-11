"""Startgeld vor Ort (#2902): Die Bestätigung „Du bist dabei“ sagt, dass beim Check-in bar oder mit Karte bezahlt wird."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from services.registration_notifications import registration_message  # noqa: E402

TOURNAMENT = {"title": "Lions Cup"}
SNAPSHOT = {"total_cents": 1500, "currency": "EUR"}


def test_onsite_confirmation_names_amount_and_checkin():
    reg = {"status": "approved", "billing_status": "onsite", "price_snapshot": SNAPSHOT}
    message = registration_message(TOURNAMENT, "approved", registration=reg)
    assert "15,00 €" in message["body"] and "beim Check-in" in message["body"] and "bar oder mit Karte" in message["body"]
    assert "beim Check-in" in message["detail"]
    assert "Rechnung" not in message["body"]


def test_invoice_and_free_confirmation_stay_without_onsite_line():
    for reg in ({"status": "approved", "billing_status": "pending", "price_snapshot": SNAPSHOT}, {"status": "approved"}):
        message = registration_message(TOURNAMENT, "approved", registration=reg)
        assert "Check-in vor Ort" not in message["body"] and "bar oder mit Karte" not in message["body"]


def test_paid_onsite_is_not_asked_again():
    reg = {"status": "checked_in", "billing_status": "paid", "price_snapshot": SNAPSHOT, "onsite_payment": {"method": "cash"}}
    assert "bar oder mit Karte" not in registration_message(TOURNAMENT, "checked_in", registration=reg)["body"]
