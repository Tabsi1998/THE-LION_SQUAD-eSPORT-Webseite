"""Ist die Zwei-Faktor-Anmeldung im Adminbereich Pflicht oder nur empfohlen (#2954)?

Der Schalter ``enforce_admin_mfa`` steht im Einstellungs-Dokument ``auth`` und ist ab Werk aus: 2FA ist dann nur
empfohlen, Login und alle Adminbereiche gehen ohne. Ist er an, gilt die Pflicht wie seit #291 (``needs_mfa``).

``needs_mfa`` ist synchron und wird an vielen Stellen gefragt. Darum hält dieses Modul den Wert im Speicher;
``get_current_user`` frischt ihn vor jeder angemeldeten Anfrage auf (höchstens alle ``CACHE_SECONDS``). Ändert der
Superadmin den Schalter, gilt er im selben Prozess sofort, in weiteren Prozessen spätestens nach ``CACHE_SECONDS``.
Solange der Wert nie gelesen wurde, gilt die Pflicht - im Zweifel strenger, nie lockerer.
"""
from __future__ import annotations

import time

SETTINGS_ID = "auth"
FIELD = "enforce_admin_mfa"
DEFAULT_ENFORCED = False
CACHE_SECONDS = 10.0

_state: dict = {"enforced": None, "db": None, "at": 0.0}
# Nur für Tests: ein fester Wert statt der Datenbank (``tests/conftest.py``).
_override: dict = {"enforced": None}


def stored_value(doc: dict | None) -> bool:
    value = (doc or {}).get(FIELD)
    return value if isinstance(value, bool) else DEFAULT_ENFORCED


async def refresh(db, *, force: bool = False) -> bool:
    """Liest den Schalter aus der Datenbank, wenn der gemerkte Wert älter ist - und gibt den geltenden Wert zurück."""
    if _override["enforced"] is not None:
        return _override["enforced"]
    now = time.monotonic()
    fresh = _state["enforced"] is not None and _state["db"] is db and now - _state["at"] < CACHE_SECONDS
    if force or not fresh:
        doc = await db.settings.find_one({"id": SETTINGS_ID}, {"_id": 0, FIELD: 1})
        remember(stored_value(doc), db)
    return bool(_state["enforced"])


def remember(enforced: bool, db=None) -> None:
    _state.update({"enforced": bool(enforced), "db": db, "at": time.monotonic()})


def admin_mfa_enforced() -> bool:
    """Der geltende Wert - ohne Datenbank, für ``needs_mfa``."""
    if _override["enforced"] is not None:
        return _override["enforced"]
    value = _state["enforced"]
    return True if value is None else bool(value)


def reset_for_tests(enforced: bool | None) -> None:
    _override["enforced"] = enforced
    _state.update({"enforced": None, "db": None, "at": 0.0})
