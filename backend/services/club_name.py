"""Der Vereinsname (#2773): überall exakt „THE LION SQUAD - eSPORTS“ – normaler Bindestrich, keine Kurzform.

Gilt als Vorgabe, solange im Branding kein ``club_name`` gespeichert ist. Nie ``upper()``: aus „eSPORTS“ würde
sonst „ESPORTS“. Der Wächter ``tests/test_club_name_spelling_unit.py`` findet falsche Schreibweisen."""
from __future__ import annotations

CLUB_NAME = "THE LION SQUAD - eSPORTS"


def club_name(branding: dict | None) -> str:
    """Der Vereinsname aus dem Branding, exakt wie gespeichert - sonst die Vorgabe."""
    return str((branding or {}).get("club_name") or "").strip() or CLUB_NAME
