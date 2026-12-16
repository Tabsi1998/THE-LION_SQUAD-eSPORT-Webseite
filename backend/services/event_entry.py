"""Eintritt bei Events anderer Veranstalter (#1689): Tickets und Preise macht dort der Veranstalter, nicht der Verein.

Ein Event mit ``owned_by_club = false`` trägt ``external_entry``:

- ``mode``: ``free`` (Eintritt frei), ``paid`` (kostenpflichtig) oder ``unknown`` (noch nicht bekannt).
- ``price``: kurzer Text, z. B. „ab 12 €“ oder „Tageskarte 15 €, Wochenende 25 €“ - nur bei ``paid``.
- ``ticket_url``: der Ticketshop des Veranstalters, nur https - bei ``free`` und ``paid``.
- ``note``: optionaler Hinweis, z. B. „Kinder bis 6 frei“.

Ein fremdes Event ohne Angabe (Altdaten) gilt als „noch nicht bekannt“ - nie als „frei“. Vereinseigene Events bleiben
bei ihrer Abrechnung (``billing``/``offer``); dieses Feld hat für sie keine Wirkung.
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

ENTRY_MODES = ("free", "paid", "unknown")
PRICE_LENGTH = 80
NOTE_LENGTH = 120
URL_LENGTH = 500


class EntryError(ValueError):
    pass


def _clean(value) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def clean_ticket_url(value) -> str | None:
    """Nur https mit einem Host - kein http, kein javascript:, keine Leerzeichen."""
    raw = str(value or "").strip()
    if not raw:
        return None
    parsed = urlparse(raw)
    if (
        parsed.scheme.lower() != "https"
        or not parsed.hostname
        or "." not in parsed.hostname
        or re.search(r"\s", raw)
        or len(raw) > URL_LENGTH
    ):
        raise EntryError("Ticket-Link: bitte eine vollständige https-Adresse eintragen (https://…).")
    return raw


def normalize(raw) -> dict | None:
    """Die Angabe aus dem Formular; ``None`` oder leer heißt „noch nicht bekannt“ (nichts gespeichert)."""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise EntryError("Eintritt: ungültige Angabe.")
    mode = raw.get("mode") or "unknown"
    if mode not in ENTRY_MODES:
        raise EntryError("Eintritt: „frei“, „kostenpflichtig“ oder „noch nicht bekannt“.")
    price = _clean(raw.get("price")) if mode == "paid" else ""
    note = _clean(raw.get("note")) if mode != "unknown" else ""
    if len(price) > PRICE_LENGTH:
        raise EntryError(f"Preisangabe: höchstens {PRICE_LENGTH} Zeichen.")
    if len(note) > NOTE_LENGTH:
        raise EntryError(f"Hinweis zum Eintritt: höchstens {NOTE_LENGTH} Zeichen.")
    ticket_url = clean_ticket_url(raw.get("ticket_url")) if mode != "unknown" else None
    return {"mode": mode, "price": price or None, "ticket_url": ticket_url, "note": note or None}


def entry_view(event: dict) -> dict | None:
    """Was Web und App bei einem fremden Event zeigen; ``None`` bei vereinseigenen Events."""
    if (event or {}).get("owned_by_club") is not False:
        return None
    stored = event.get("external_entry") if isinstance(event.get("external_entry"), dict) else None
    if not stored or stored.get("mode") not in ENTRY_MODES:
        return {"mode": "unknown", "price": None, "ticket_url": None, "note": None}
    return {key: stored.get(key) for key in ("mode", "price", "ticket_url", "note")}


_PRICE_NUMBER = re.compile(r"(\d+(?:[.,]\d{1,2})?)")


def json_ld_offer(event: dict, page_url: str) -> dict | None:
    """``offers`` für die strukturierten Daten (#1688): bei fremden Events Preis und Ticket-Link des Veranstalters.

    Der Preis ist ein freier Text; als Zahl geht nur die erste Zahl darin mit (etwa 12 aus „ab 12 €“). Ohne Zahl
    bleibt der Preis weg - lieber keine Angabe als eine falsche. „Noch nicht bekannt“ und abgesagte Events liefern kein
    Angebot - dann gilt die Anmeldung (#1688), wenn es eine gibt.
    """
    entry = entry_view(event)
    if not entry or entry["mode"] == "unknown" or event.get("status") == "cancelled":
        return None
    offer = {"@type": "Offer", "url": entry.get("ticket_url") or page_url, "priceCurrency": "EUR"}
    if entry["mode"] == "free":
        offer["price"] = "0"
        return offer
    match = _PRICE_NUMBER.search(entry.get("price") or "")
    if match:
        offer["price"] = match.group(1).replace(",", ".")
    return offer
