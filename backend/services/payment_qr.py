"""Zahlungs-QR-Code bei Rechnungen (#1244): die Angaben für eine Überweisung je offener Rechnung.

Neben „Online bezahlen“ bekommt jede eigene, offene Rechnung ihre Überweisungsangaben: Kontoinhaber, IBAN und BIC des
Vereinskontos aus den Rechnungskonditionen (``invoice_bank_account_id``), dazu offener Betrag und Rechnungsnummer. Den
EPC-QR-Code („GiroCode“) baut der Browser daraus; die App zeigt dieselben Angaben später zum Kopieren.

- Dolibarr wird nur gelesen (``GET /bankaccounts/{id}``, Recht „Bankkonten einsehen“) - nie geschrieben.
- Die Kontodaten liegen nur kurz im Speicher des Servers (``CACHE_SECONDS``), nie in der Datenbank; die IBAN steht in
  keiner Meldung und in keinem Log. Die Verwaltung sieht sie nur gekürzt.
- Geht etwas nicht (Einstellung aus, kein Konto gewählt, kein Leserecht, IBAN fehlt oder ist falsch …), gibt es keinen
  Code, nur „Online bezahlen“ - und die Verwaltung liest bei den Rechnungskonditionen den Grund.
- Nur Euro, nur ein offener Betrag zwischen 0,01 und 999.999.999,99 (die Grenzen des EPC-Formats).
- Nennt ein Beleg ein anderes Konto als das gewählte (Kern-API ``fk_account``), gibt es keinen Code - nie ein anderes
  Konto als auf dem PDF. Der Abruf des Kontos wartet höchstens fünf Sekunden ohne Wiederholung; ein Ausfall wird eine
  Minute gemerkt.
"""
from __future__ import annotations

import re
import time
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from services.dolibarr_client import DolibarrClient, DolibarrError

CACHE_SECONDS = 600
FAILURE_CACHE_SECONDS = 60   # Dolibarr gestört: eine Minute nicht erneut fragen, die Rechnungsliste wartet sonst jedes Mal
MAX_NAME = 70
MAX_REFERENCE = 140
MIN_AMOUNT = Decimal("0.01")
MAX_AMOUNT = Decimal("999999999.99")
CENT = Decimal("0.01")
PAYABLE_STATUSES = ("open", "overdue")
BIC_PATTERN = re.compile(r"[A-Z]{6}[A-Z0-9]{2}([A-Z0-9]{3})?")

REASON_TEXTS = {
    "off": "Ausgeschaltet – bei offenen Rechnungen gibt es nur „Bezahlen“.",
    "not_connected": "Dolibarr ist nicht angebunden – ohne Vereinskonto gibt es keinen Zahlungs-QR-Code.",
    "no_account": "Kein Bankkonto gewählt – oben unter „Bankkonto“ das Vereinskonto wählen.",
    "forbidden": "Dem Website-Benutzer fehlt in Dolibarr das Recht „Bankkonten einsehen“ (Modul Banken/Kassen) – ohne kann die "
                 "Website Kontoinhaber und IBAN nicht lesen. Recht vergeben, dann diese Seite neu laden.",
    "not_found": "Das gewählte Bankkonto gibt es in Dolibarr nicht (mehr) – oben ein anderes Konto wählen.",
    "closed": "Das gewählte Bankkonto ist in Dolibarr geschlossen – oben ein offenes Konto wählen.",
    "no_iban": "Beim gewählten Konto steht in Dolibarr keine IBAN – in Dolibarr unter Bank/Kasse → Konto → Ändern eintragen.",
    "bad_iban": "Die IBAN des gewählten Kontos ist in Dolibarr falsch (Prüfziffer passt nicht) – in Dolibarr prüfen.",
    "no_owner": "Beim gewählten Konto fehlt in Dolibarr der Kontoinhaber – in Dolibarr unter Bank/Kasse → Konto → Ändern eintragen.",
    "currency": "Das gewählte Konto führt nicht Euro – der Zahlungs-QR-Code gilt nur für Euro-Überweisungen.",
}

_cache: dict[tuple[str, int], tuple[float, dict]] = {}


def forget() -> None:
    """Den kurzen Zwischenstand leeren (Tests, neue Einstellung)."""
    _cache.clear()


def enabled(settings: dict) -> bool:
    """„Zahlungs-QR-Code bei Rechnungen“ - Vorgabe an (Wahl des Betreibers vom 07.10.2026)."""
    return settings.get("invoice_payment_qr") is not False


def normalize_iban(value) -> str:
    return re.sub(r"\s+", "", str(value or "")).upper()


def iban_valid(iban: str) -> bool:
    """Form und Prüfziffer (ISO 13616, mod 97)."""
    if not re.fullmatch(r"[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}", iban or ""):
        return False
    moved = iban[4:] + iban[:4]
    return int("".join(str(int(ch, 36)) for ch in moved)) % 97 == 1


def mask_iban(iban: str) -> str:
    """Für die Verwaltung: Land, Prüfziffer und die letzten vier Stellen - der Rest gekürzt."""
    groups = max(1, (len(iban) - 8 + 3) // 4)
    return " ".join([iban[:4], *(["••••"] * groups), iban[-4:]])


def clean_bic(value) -> str:
    """Die BIC, wenn sie wie eine aussieht - sonst leer (bei EPC-Version 002 ist sie freiwillig)."""
    bic = re.sub(r"\s+", "", str(value or "")).upper()
    return bic if BIC_PATTERN.fullmatch(bic) else ""


def _one_line(value) -> str:
    return " ".join(str(value or "").split())


def account_view(raw: dict) -> dict:
    """Ein Dolibarr-Konto als Überweisungsziel - oder der Grund, warum es keins ist."""
    if str(raw.get("clos") or "0") not in ("0", ""):
        return {"ok": False, "reason": "closed"}
    currency = str(raw.get("currency_code") or "EUR").upper()
    if currency != "EUR":
        return {"ok": False, "reason": "currency"}
    iban = normalize_iban(raw.get("iban") or raw.get("iban_prefix"))
    if not iban:
        return {"ok": False, "reason": "no_iban"}
    if not iban_valid(iban):
        return {"ok": False, "reason": "bad_iban"}
    name = _one_line(raw.get("owner_name") or raw.get("proprio"))[:MAX_NAME].strip()
    if not name:
        return {"ok": False, "reason": "no_owner"}
    return {"ok": True, "id": _account_id(raw.get("id")), "name": name, "iban": iban, "bic": clean_bic(raw.get("bic")), "label": _one_line(raw.get("label") or raw.get("ref"))}


async def club_account(settings: dict, client: DolibarrClient | None = None, *, fresh: bool = False) -> dict:
    """Das Vereinskonto aus den Rechnungskonditionen - aus dem kurzen Zwischenstand oder frisch aus Dolibarr."""
    if not enabled(settings):
        return {"ok": False, "reason": "off"}
    if settings.get("mode") == "off":
        return {"ok": False, "reason": "not_connected"}
    try:
        account_id = int(settings.get("invoice_bank_account_id") or 0)
    except (TypeError, ValueError):
        account_id = 0
    if account_id < 1:
        return {"ok": False, "reason": "no_account"}
    key = (str(settings.get("base_url") or ""), account_id)
    hit = _cache.get(key)
    if hit and not fresh and hit[0] > time.monotonic():
        return hit[1]
    try:
        client = client or DolibarrClient(settings)
        raw = await client.bank_account(account_id)
    except DolibarrError as exc:
        if exc.kind in ("forbidden", "unauthorized", "not_found"):
            # 401 wie 403 (wie `_rows` im Client): dem Website-Benutzer fehlt das Recht auf die Konten.
            view = {"ok": False, "reason": "not_found" if exc.kind == "not_found" else "forbidden"}
        else:
            # Ausfall: kein Code, kurz gemerkt - die Liste wartet nicht bei jedem Laden erneut auf Dolibarr.
            view = {"ok": False, "reason": "unavailable", "reason_text": f"Dolibarr: {exc.text}"}
            _cache[key] = (time.monotonic() + FAILURE_CACHE_SECONDS, view)
            return view
    else:
        view = account_view(raw)
    _cache[key] = (time.monotonic() + CACHE_SECONDS, view)
    return view


def _account_id(value) -> int | None:
    try:
        number = int(value or 0)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def transfer_for(row: dict, account: dict, invoice_account=None) -> dict | None:
    """Die Überweisungsangaben eines Belegs: nur offen, keine Gutschrift, Euro, Betrag im EPC-Rahmen, mit Nummer.

    ``invoice_account`` ist das Konto, das am Beleg steht (Kern-API: ``fk_account``). Nennt der Beleg ein anderes Konto als
    das gewählte - ein früheres oder ein in Dolibarr händisch angelegter Beleg -, gibt es keine Angaben: Der Code soll nie
    ein anderes Konto zeigen als das PDF. Ohne Konto am Beleg (auch beim Vereinsmodul, das keins nennt) gilt das gewählte."""
    if row.get("status") not in PAYABLE_STATUSES or row.get("type") == "credit_note":
        return None
    if str(row.get("currency") or "EUR").upper() != "EUR":
        return None
    named = _account_id(invoice_account)
    if named and named != account.get("id"):
        return None
    try:
        # Kaufmännisch auf den Cent wie auf der Rechnung - round() rundet 2.675 binär auf 2.67.
        amount = Decimal(str(row.get("remaining"))).quantize(CENT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return None
    reference = _one_line(row.get("ref"))[:MAX_REFERENCE]
    if not amount.is_finite() or not MIN_AMOUNT <= amount <= MAX_AMOUNT or not reference:
        return None
    return {"name": account["name"], "iban": account["iban"], "bic": account["bic"], "amount": float(amount), "currency": "EUR", "reference": reference}


def with_transfers(rows: list[dict], account: dict, invoice_accounts: dict | None = None) -> list[dict]:
    """Neue Zeilen mit ``transfer`` - die gespeicherten bleiben ohne Bankdaten. ``invoice_accounts``: Konto je Beleg-Schlüssel."""
    out = []
    for row in rows:
        transfer = transfer_for(row, account, (invoice_accounts or {}).get(row.get("key")))
        out.append({**row, "transfer": transfer} if transfer else row)
    return out


async def admin_status(settings: dict, client: DolibarrClient | None = None) -> dict:
    """Für die Rechnungskonditionen: an oder aus, ob der Code erscheint, sonst warum - frisch gelesen, IBAN gekürzt."""
    view = await club_account(settings, client, fresh=True)
    if view["ok"]:
        account = {"name": view["name"], "iban": mask_iban(view["iban"]), "bic": view["bic"], "label": view["label"]}
        return {"enabled": True, "ready": True, "reason": None, "reason_text": "", "account": account}
    reason = view["reason"]
    return {"enabled": enabled(settings), "ready": False, "reason": reason,
            "reason_text": view.get("reason_text") or REASON_TEXTS.get(reason, ""), "account": None}
