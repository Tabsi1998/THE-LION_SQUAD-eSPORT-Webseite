"""Die eigene Anmeldung nennt die gewählte Zahlweise (#2902): bei „wählbar“ und noch ohne Preis (z. B. Warteliste)
sagt die Turnierseite sonst „Du wählst bei der Anmeldung …“, obwohl schon gewählt ist."""

from routes.tournament_common import _public_registration

REG = {"id": "r1", "tournament_id": "t1", "user_id": "u1", "status": "waitlist", "fee_payment": "onsite"}


def test_own_registration_shows_fee_payment():
    out = _public_registration(REG, {"id": "u1"}, False)
    assert out["fee_payment"] == "onsite"


def test_other_registration_hides_fee_payment():
    out = _public_registration(REG, {"id": "u2"}, False)
    assert "fee_payment" not in out
    out = _public_registration(REG, None, False)
    assert "fee_payment" not in out


def test_own_registration_without_choice_has_no_field():
    out = _public_registration({**REG, "fee_payment": None}, {"id": "u1"}, False)
    assert "fee_payment" not in out
