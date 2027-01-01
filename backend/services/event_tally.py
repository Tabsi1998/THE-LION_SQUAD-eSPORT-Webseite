"""Getränke-Strichliste am Event (#2616, Stufe 1): Getränke mit Preisen, Striche am Handy oder am Terminal vor Ort.

Bezahlt wird vor Ort - die Verwaltung hakt je Person „bezahlt“ ab. Eine Rechnung in Dolibarr kommt erst in Stufe 2
(nach Silvester); die Daten sind dafür schon so geformt: Summe je Gast, Stand offen/bezahlt, wer abgehakt hat.

**Je Event einstellbar** (``event_tallies``, eine Zeile je Event): Strichliste an/aus, die Getränke, abgeschlossen.
Ohne Zeile oder mit „aus“ verhält sich das Event wie vorher - die Event-Seite bekommt kein ``tally``.

**Getränke** kommen aus den Dolibarr-Produkten des Vereins - derselbe Weg wie die Leistungen der Event-Preise
(``dolibarr_billing.service_view``). Gibt es in Dolibarr eine Produkt-Kategorie „Getränke“, kommen nur deren Artikel,
sonst alle verkäuflichen Waren (keine Leistungen wie Mitgliedsbeiträge). Je Getränk eine Momentaufnahme (Produkt-ID,
Name, Preis beim Hinzufügen): ändert sich der Preis in Dolibarr, bleiben Liste und gesetzte Striche, wie sie sind, bis
die Verwaltung den Preis bewusst neu übernimmt - auch dann behält jeder Strich den Preis, zu dem er gesetzt wurde. Ist
Dolibarr nicht eingerichtet oder nicht erreichbar, nimmt die Verwaltung ein Getränk von Hand auf (``source = manual``).
Das **Bild** eines Getränks (#2634) ist eine Momentaufnahme wie der Preis: die erste Bilddatei des Produkts, geprüft und als
eigenes Bild der Website abgelegt (``services.event_tally_images``); eigene Einträge bekommen ihr Bild per Upload. Ein
Strich trägt kein Bild - es gehört zum Getränk.

**Bestand** (#2655): Mit einem gewählten Lager aus dem Dolibarr des Vereins bucht jeder Strich eines Getränks aus Dolibarr
eine Lagerbewegung (−1, Zurücknehmen +1) - über die Ausgangs-Warteschlange in ``services.event_tally_stock``, nie während
des Tipps. Bei 0 nehmen Terminal und Handy das Getränk nicht mehr (unter der Sperre der Liste), die Verwaltung schon.

**Gast als Schlüssel**: Eine Liste gehört einem Gast ``guest_key`` aus Art und Kennung:

- ``user:<Konto>`` - Angemeldete mit Konto. Das Konto steht als ``user_id`` daneben (Rechte, Kontolöschung, Auskunft).
- ``door:<Anmeldung>`` - an der Tür Eingetragene ohne Konto (#2127). Kein Konto, also weder Handy noch Auskunft; ihr
  Name fällt nach der Frist des Adminprotokolls weg wie an der Anmeldung (``ops_alerts.purge_old_logs``).
- ``companion:<Begleitung>`` - Begleitpersonen (#2615) mit eigener Kachel („Begleitung von …“) und Liste; sie zahlen
  selbst. Nur der Name geht ans Terminal, nie Mail-Adresse, Link oder Konto der Begleitung.

Striche setzen nur Angemeldete (angemeldet oder eingecheckt) - keine Warteliste, keine Abgemeldeten, keine gelöschten
Konten. Das Terminal sieht nie ``guest_key`` und Konto-Kennungen, nur eine Kennung je Anmeldung (``r:<Anmeldung>``).

**Zeitfenster**: Am Handy und am Terminal gehen Striche ab zwei Stunden vor Beginn bis zwölf Stunden nach dem Ende
(mehrtägig: Ende des letzten Tags). Die Verwaltung korrigiert jederzeit.

**Ein Strich ist eine Zeile** (``event_tally_marks``): Gleichzeitige Striche am Terminal und am Handy gehen nie
verloren, und jeder Tipp trägt eine Kennung (``tap_id``, eindeutig je Event) - ein Doppeltipp oder eine wiederholte
Anfrage setzt keinen zweiten Strich. Setzen, Zurücknehmen und Abschließen laufen je Event unter einer Sperre: nach dem
Abschluss rutscht kein Strich mehr durch. Zurückgenommen wird nie gelöscht - die Zeile bekommt ``revoked_*`` (wer,
wann, über welchen Weg). Wer zurücknimmt: am Handy nur Striche, die die Person selbst am Handy gesetzt hat; am Terminal
nur Striche dieses Terminals und nur zwei Minuten lang; die Verwaltung jeden - nach dem Abschluss nur mit Grund.

**Terminal**: ein Zugangslink (``access_links``) mit der einzigen Freigabe ``tally`` für genau ein Event - wie der
Anzeige-Schlüssel der TV-Tafeln, gespeichert nur als Hash. Er liest im Zeitfenster Namen der Angemeldeten und Getränke
und setzt Striche, sonst nichts: keine Summen anderer, keine Event-Seite, keine Verwaltung. Nur direkt nach dem Setzen
nennt er die Summe des Gasts, für den gerade getippt wurde.

**Zahlungen sind Zeilen** (#2633, Stufe 2, Teil 3): je Gast eine Zeile in ``event_tally_payments`` mit der Liste
``entries`` - jede Zahlung mit Betrag, Zeit und wer abgehakt hat. Bezahlt ist die Summe der nicht stornierten Zahlungen;
``paid_cents``, ``paid_at`` und ``paid_by`` stehen daneben als Abbild (letzte Zahlung). Abhaken bucht den Rest bis zum
Betrag, den die Kasse gesehen hat; „Haken weg“ storniert nur die **letzte** Zahlung - frühere Teilzahlungen bleiben.
Storniert wird nie gelöscht (``revoked_*``). Ein Stand von vor Teil 3 (nur die Summe) gilt als eine Zahlung.

**Guthaben**: Die Kasse nimmt auch einen freien Betrag an (``pay_in``) - mitten am Abend und auch mehr, als offen ist. Was über
der Summe liegt, ist Guthaben (``overpaid_cents``); weitere Striche zehren es auf. Den Rest zahlt die Kasse aus
(``pay_out``): eine Zeile mit negativem Betrag, höchstens das Guthaben.

**Getränkekonto** (#3328): Mit Website-Konto wandern Guthaben und kleine offene Beträge auf die nächste Liste, größere werden
eine Rechnung (``services.event_tally_settle``). Der Stand steht in jeder offenen Liste schon dabei und kommt mit dem ersten
Strich oder Geld als eigene Zeile herein (``_with_account``); gerechnet wird in ``services.event_tally_account``.

**Selbst einzahlen** (auf Vertrauen): Jede Person wirft ihr Geld selbst in die Kassa und trägt es am Terminal
(``pay_terminal``) oder für sich am Handy (``pay_self``) ein - passend oder mehr. Es ist dieselbe Zahlung wie an der Kasse, mit
dem Weg (``via``, Terminal mit Name des Tablets), damit die Kasse sieht, was niemand nachgezählt hat. Was offen ist, nennt das
Terminal erst nach „Geld einwerfen“ bei einem Namen (``terminal_cash``) - die Namensliste bleibt ohne Summen.

**Datenschutz**: Striche und Zahlungsstand gehören zur Person - Auskunft unter ``event_tally_marks`` und
``event_tally_payments``. Bei der Kontolöschung bleiben Beträge und Zählung für die Kasse des Vereins, der Name wird
überschrieben - wie bei den Anmeldungen. Aufbewahrt wird wie die Anmeldungen: mit dem Event.
"""
from __future__ import annotations

import asyncio
import csv
import html
import io
import logging
import re
from contextlib import nullcontext
from datetime import datetime, timedelta

from pymongo.errors import DuplicateKeyError

from models import new_id, now_utc
from services import event_tally_account as account
from services import event_tally_stock, event_tally_undo
from services.csv_safe import safe_cell
from services.log_safe import log_safe
from services.mutation_lock import MutationLockBusy, mutation_lock
from services.date_text import as_utc

logger = logging.getLogger("tls.events.tally")

ELIGIBLE_STATUSES = ("registered", "checked_in")
GUEST_USER = "user"
# An der Tür Eingetragene ohne Konto (#2127): eigene Liste, Kennung ist die Anmeldung.
GUEST_DOOR = "door"
# Begleitpersonen (#2615): eigene Liste je Begleitung, sie zahlen selbst. Kacheln und Rechte kommen mit #2615.
GUEST_COMPANION = "companion"
GUEST_KINDS = (GUEST_USER, GUEST_DOOR, GUEST_COMPANION)
GUEST_KIND_LABELS = {GUEST_USER: "Angemeldet", GUEST_DOOR: "An der Tür", GUEST_COMPANION: "Begleitung"}
# Was das Terminal statt des Gast-Schlüssels sieht: die Anmeldung, nie das Konto.
HANDLE_PREFIX = "r:"

VIA_WEB, VIA_TERMINAL, VIA_ADMIN = "web", "terminal", "admin"
VIA_LABELS = {VIA_WEB: "Handy/Website", VIA_TERMINAL: "Terminal", VIA_ADMIN: "Verwaltung"}
SOURCE_DOLIBARR, SOURCE_MANUAL = "dolibarr", "manual"
SOURCE_LABELS = {SOURCE_DOLIBARR: "aus Dolibarr", SOURCE_MANUAL: "eigener Eintrag"}

TERMINAL_GRANT = "tally"
TERMINAL_LABEL_MAX = 60
TERMINAL_LIMIT = 10
# Am Terminal lässt sich ein Strich nur so lange zurücknehmen - danach Handy oder Verwaltung.
TERMINAL_UNDO_SECONDS = 120
# Das Zeitfenster für Handy und Terminal: ab so lange vor Beginn bis so lange nach dem Ende.
OPEN_BEFORE = timedelta(hours=2)
OPEN_AFTER = timedelta(hours=12)
# Den Bestand aus dem Dolibarr-Lager liest der Job schon so lange vor Beginn nach (#2655) - Aufbau und Befüllung vor Ort.
STOCK_READ_BEFORE = timedelta(hours=24)
DRINK_LIMIT = 40
NAME_MIN, NAME_MAX = 2, 80
REASON_MAX = 200
# Ein Getränk über 100 € ist ein Tippfehler; 0 € geht (Wasser, Freigetränk).
PRICE_MAX_CENTS = 100_00
# Mehr Striche je Gast und Event sind kein Abend mehr, sondern ein Fehler oder Unfug am Terminal.
MARKS_PER_GUEST = 300
# Eine einzelne Einzahlung über 500 € ist an der Bar ein Tippfehler.
PAY_IN_MAX_CENTS = 500_00
TAP_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
# So lange wartet ein Strich bzw. der Abschluss auf die Sperre der Liste.
LOCK_WAIT = 3.0
# Dolibarr: höchstens so viele Artikel, und höchstens so lange warten, bis die Auswahl steht.
PRODUCT_MAX = 1000
PRODUCT_WAIT_SECONDS = 15.0
# Verglichen wird ohne Groß/klein und ohne Akzente („Getränke“, „getraenke“, „GETRANKE“).
DRINK_CATEGORY_NAMES = ("getranke", "getraenke")
GONE = "Gelöschter User"

STATUS_LABELS = {"open": "Offen", "closed": "Abgeschlossen"}
PAY_LABELS = {"none": "Keine Striche", "open": "Offen", "paid": "Bezahlt"}
REASON_TEXTS = {
    "login": "Striche setzen können nur Angemeldete – melde dich zuerst an.",
    "not_registered": "Striche setzen können nur Angemeldete dieses Events.",
    "waitlist": "Du stehst auf der Warteliste – Striche setzen kannst du, sobald du nachrückst.",
    "cancelled": "Du hast dich abgemeldet – Striche setzen können nur Angemeldete.",
    "no_show": "Du bist als nicht erschienen eingetragen – Striche setzen können nur Angemeldete.",
}
CLOSED_TEXT = "Die Strichliste ist abgeschlossen – neue Striche und Zurücknehmen gehen nicht mehr."
CLOSED_PAY_TEXT = "Die Strichliste ist abgeschlossen – bezahlt wird jetzt bei der Verwaltung."
OFF_TEXT = "Bei diesem Event gibt es keine Strichliste."
BUSY_TEXT = "Gerade ist viel los an der Strichliste – bitte gleich noch einmal tippen."
ON_INVOICE_TEXT = ("Die Striche dieser Person stehen schon auf einer Rechnung – zuerst die Rechnung unter „Zahlungen“ stornieren "
                   "(eine fertige in Dolibarr gutschreiben).")
NOT_HERE_TEXT = "Striche gibt es nur für Angemeldete dieses Events."


class TallyError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


# ---------------------------------------------------------------- Grundlagen

def guest_key(kind: str, ref: str) -> str:
    return f"{kind}:{ref}"


def split_key(key: str) -> tuple[str, str]:
    kind, _, ref = str(key or "").partition(":")
    if kind not in GUEST_KINDS or not ref or len(ref) > 120:
        raise TallyError(400, "Unbekannter Gast.")
    return kind, ref


def _lock(db, event_id: str):
    """Setzen, Zurücknehmen und Abschließen je Event nacheinander - nach dem Abschluss rutscht kein Strich durch."""
    return mutation_lock(db, f"event_tally:{event_id}", wait_seconds=LOCK_WAIT)


async def tally_doc(db, event_id: str) -> dict | None:
    return await db.event_tallies.find_one({"event_id": event_id}, {"_id": 0})


def is_enabled(doc: dict | None) -> bool:
    return bool((doc or {}).get("enabled"))


def is_closed(doc: dict | None) -> bool:
    return bool((doc or {}).get("closed_at"))


def _status(doc: dict | None) -> str:
    return "closed" if is_closed(doc) else "open"


def _normalized(text) -> str:
    from services.event_lead import normalized

    return normalized(text)


def _dt(value) -> datetime | None:
    """Ein gespeicherter Zeitpunkt in UTC - ohne Zone gilt die Wiener Uhr (#1568, ``date_text.as_utc``)."""
    return as_utc(value)


def _clean_text(value, *, low: int, high: int, what: str) -> str:
    text = " ".join(str(value or "").split())
    if not low <= len(text) <= high:
        raise TallyError(400, f"{what}: {low} bis {high} Zeichen.")
    return text


def _reason(value, *, required: bool) -> str:
    text = " ".join(str(value or "").split())[:REASON_MAX]
    if required and len(text) < 3:
        raise TallyError(400, "Die Liste ist abgeschlossen – eine Korrektur braucht einen Grund (mindestens 3 Zeichen).")
    return text


def _price(value) -> int:
    from services.pricing import PricingError, cents_from_amount

    if value in (None, "") or isinstance(value, bool):
        raise TallyError(400, "Bitte einen Preis angeben (0 geht auch).")
    try:
        cents = cents_from_amount(value)
    except PricingError as exc:
        raise TallyError(400, f"Preis: {exc}") from exc
    if cents > PRICE_MAX_CENTS:
        raise TallyError(400, "Preis: höchstens 100 € je Getränk.")
    return cents


def _tap(value) -> str:
    """Die Kennung eines Tipps: von der Seite mitgegeben (ein Doppeltipp sendet dieselbe), sonst neu."""
    if value in (None, ""):
        return new_id()
    text = str(value)
    if not TAP_ID.match(text):
        raise TallyError(400, "Ungültige Kennung des Tipps.")
    return text


def _drink_public(drink: dict, levels: dict | None = None) -> dict:
    """Ein Getränk für Handy und Terminal: Name, Preis und - wenn es eins hat - die Adresse seines Bilds auf der Website
    (#2634), nie etwas aus Dolibarr. Mit Bestand (#2655) dazu ``sold_out`` und ``stock_left`` (erst ab 5 Stück eine Zahl) -
    ohne Bestand fehlen beide, die Antwort sieht aus wie vorher."""
    from services.event_tally_images import public_url

    view = {"id": drink["id"], "name": drink.get("name") or "", "price_cents": int(drink.get("price_cents") or 0),
            "image_url": public_url(drink)}
    if levels and event_tally_stock.tracked(drink) and int(drink["product_id"]) in levels:
        view.update(event_tally_stock.public_fields(levels[int(drink["product_id"])]))
    return view


def _drink_images(doc: dict | None) -> dict[str, str | None]:
    """Das Bild je Getränk (auch inaktive) - für die Striche: das Bild gehört zum Getränk, nicht zum Strich (#2634)."""
    from services.event_tally_images import public_url

    return {drink["id"]: public_url(drink) for drink in (doc or {}).get("drinks") or [] if drink.get("id")}


def _active_drinks(doc: dict | None, levels: dict | None = None) -> list[dict]:
    return [_drink_public(drink, levels) for drink in (doc or {}).get("drinks") or [] if drink.get("active", True)]


async def _public_levels(db, doc: dict | None) -> dict:
    return await event_tally_stock.public_levels(db, doc)


def _drink(doc: dict, drink_id: str, *, allow_inactive: bool = False) -> dict:
    drink = next((row for row in doc.get("drinks") or [] if row.get("id") == drink_id), None)
    if not drink or (not allow_inactive and not drink.get("active", True)):
        raise TallyError(409, "Dieses Getränk steht nicht (mehr) auf der Liste – bitte neu laden.")
    return drink


def payment_entries(payment: dict | None) -> list[dict]:
    """Die Zahlungen eines Gasts, älteste zuerst (Teil 3). Ein Stand von vor Teil 3 kennt nur die Summe - er gilt als eine
    Zahlung mit fester Kennung, damit die Kasse auch sie stornieren kann."""
    payment = payment or {}
    if "entries" in payment:
        return [dict(entry) for entry in payment.get("entries") or []]
    cents = int(payment.get("paid_cents") or 0)
    if cents <= 0:
        return []
    return [{"id": f"alt-{payment.get('id') or payment.get('guest_key') or ''}", "cents": cents,
             "paid_at": payment.get("paid_at") or payment.get("updated_at"), "paid_by": payment.get("paid_by"),
             "revoked_at": None, "revoked_by": None, "revoke_reason": ""}]


def _active_entries(entries: list[dict]) -> list[dict]:
    return [entry for entry in entries if not entry.get("revoked_at")]


def _payer(entry: dict, people: dict[str, str]) -> str:
    """Wer die Zahlung eingetragen hat: ein Name aus der Kasse oder „selbst“ am Handy bzw. am Terminal."""
    if entry.get("via") == VIA_TERMINAL:
        return f"selbst am Terminal ({entry['device_label']})" if entry.get("device_label") else "selbst am Terminal"
    if entry.get("via") == VIA_WEB:
        return "selbst am Handy"
    return people.get(entry.get("paid_by") or "", "")


def is_payout(entry: dict) -> bool:
    """Eine Auszahlung von Guthaben - als negativer Betrag gespeichert, damit jede Summe von selbst stimmt."""
    return account.is_cash(entry) and int(entry.get("cents") or 0) < 0


def _cash_entries(entries: list[dict]) -> list[dict]:
    """Die gültigen Zeilen mit barem Geld - ohne Übertrag und Rechnung (#3328)."""
    return [entry for entry in _active_entries(entries) if account.is_cash(entry)]


def paid_sum(payment: dict | None) -> int:
    """Bezahlt ist, was in nicht stornierten Zahlungen steht."""
    return sum(int(entry.get("cents") or 0) for entry in _active_entries(payment_entries(payment)))


async def entries_by_guest(db, event_ids: list[str]) -> dict[str, dict[str, list[dict]]]:
    """Je Event und Gast die gültigen Zahlungszeilen - für Übersicht, Barverkauf in Dolibarr und Abrechnung."""
    out: dict[str, dict[str, list[dict]]] = {}
    async for row in db.event_tally_payments.find({"event_id": {"$in": list(event_ids)}},
                                                  {"_id": 0, "id": 1, "event_id": 1, "guest_key": 1, "paid_cents": 1,
                                                   "paid_at": 1, "paid_by": 1, "updated_at": 1, "entries": 1}):
        out.setdefault(row["event_id"], {})[row["guest_key"]] = _active_entries(payment_entries(row))
    return out


def pay_state(total_cents: int, paid_cents: int) -> dict:
    """Stand je Gast: „bezahlt“, sobald das Abgehakte die Summe deckt; ein Strich danach macht ihn wieder offen."""
    total, paid = int(total_cents or 0), int(paid_cents or 0)
    if total <= 0 and paid == 0:
        state = "none"
    elif paid >= total:
        state = "paid"
    else:
        state = "open"
    return {"total_cents": total, "paid_cents": paid, "balance_cents": max(total - paid, 0),
            "overpaid_cents": max(paid - total, 0), "pay_status": state, "pay_label": PAY_LABELS[state]}


# ---------------------------------------------------------------- Zeitfenster

def window(event: dict, now: datetime) -> tuple[str, str]:
    """Ob Handy und Terminal gerade Striche nehmen: ``open``, ``before``, ``after`` oder ``none`` - mit einem Satz dazu.
    Ohne lesbaren Beginn gibt es kein offenes Fenster (Nachprüfung F): die Verwaltung trägt weiter ein."""
    from services.date_text import format_moment

    start = _dt(event.get("start_date"))
    if not start:
        return "none", ("Die Strichliste öffnet erst, wenn das Event einen Beginn hat – am Handy und am Terminal geht noch nichts. "
                        "Die Verwaltung trägt Striche ein.")
    end = _dt(event.get("end_date")) or start
    opens, closes = start - OPEN_BEFORE, max(end, start) + OPEN_AFTER
    if now < opens:
        return "before", f"Die Strichliste öffnet {format_moment(opens, now=now)} – zwei Stunden vor Beginn."
    if now >= closes:
        return "after", ("Die Strichliste ist am Handy und am Terminal zu – zwölf Stunden nach dem Ende. "
                         "Korrekturen macht die Verwaltung.")
    return "open", ""


def stock_window(event: dict, now: datetime) -> bool:
    """Ob der Job den Bestand gerade nachliest: ab ``STOCK_READ_BEFORE`` vor Beginn (Aufbau und Befüllung vor Ort sehen ihn
    schon aktuell), solange die Strichliste am Handy und am Terminal offen ist - danach nicht mehr. Ohne Beginn nie."""
    start = _dt(event.get("start_date"))
    if not start:
        return False
    end = _dt(event.get("end_date")) or start
    return start - STOCK_READ_BEFORE <= now < max(end, start) + OPEN_AFTER


async def stock_job(db) -> dict:
    """Zeitjob ``event_tally_stock`` (#2655): Lagerbuchungen schicken, den Bestand ab 24 h vor Beginn bis zum Ende des
    Zeitfensters nachlesen."""
    return await event_tally_stock.job(db, is_open=stock_window)


def _require_window(event: dict) -> None:
    state, text = window(event, now_utc())
    if state != "open":
        raise TallyError(409, text)


# ---------------------------------------------------------------- Gäste

GUEST_FIELDS = {"_id": 0, "id": 1, "user_id": 1, "display_name": 1, "status": 1, "walk_in": 1, "anonymized_at": 1,
                "companions": 1, "companions_anonymized_at": 1}
# Was das Terminal für eine Begleitung kennt: ihre Kennung in der Anmeldung (``c:<Begleitung>``), nie das Konto.
COMPANION_HANDLE_PREFIX = "c:"


def _guest_of(registration: dict) -> dict | None:
    """Der Gast einer Anmeldung: mit Konto ``user:``, an der Tür ohne Konto ``door:``. Gelöschte Konten nie."""
    if not registration or registration.get("anonymized_at"):
        return None
    name = registration.get("display_name") or "Teilnehmer"
    base = {"name": name, "registration_id": registration.get("id"), "handle": f"{HANDLE_PREFIX}{registration.get('id')}"}
    # An der Tür (#2127) steht in ``user_id`` nur ein Platzhalter („walkin:…“) für den Index - kein Konto.
    if registration.get("walk_in"):
        return {"key": guest_key(GUEST_DOOR, registration["id"]), "kind": GUEST_DOOR, "user_id": None, **base}
    if registration.get("user_id"):
        return {"key": guest_key(GUEST_USER, registration["user_id"]), "kind": GUEST_USER, "user_id": registration["user_id"], **base}
    return None


def _companion_guest(registration: dict | None, companion_id: str) -> dict | None:
    """Eine Begleitung (#2615) als eigener Gast: nur, solange sie in einer nicht gelöschten Anmeldung mit Namen steht.
    Herausgenommen (abgesagt), mit der Anmeldung abgemeldet oder geschwärzt (Kontolöschung, Frist) gibt es sie nicht.
    Nur der Name geht weiter - Mail-Adresse, Link und Konto der Begleitung bleiben in der Anmeldung."""
    from services.event_companions import ANONYMOUS_NAME, companions_of

    if not registration or registration.get("anonymized_at") or registration.get("companions_anonymized_at"):
        return None
    item = next((entry for entry in companions_of(registration) if entry.get("id") == companion_id), None)
    name = " ".join(str((item or {}).get("name") or "").split())
    if not item or not name or name == ANONYMOUS_NAME:
        return None
    owner = registration.get("display_name") or "Teilnehmer"
    return {"key": guest_key(GUEST_COMPANION, companion_id), "kind": GUEST_COMPANION, "user_id": item.get("user_id") or None,
            "name": name, "registration_id": registration.get("id"), "handle": f"{COMPANION_HANDLE_PREFIX}{companion_id}",
            "tag": f"Begleitung von {owner}"}


def _guest_for_key(registration: dict | None, key: str) -> dict | None:
    """Der Gast zu einem Schlüssel - nur, wenn Schlüssel und Anmeldung zusammenpassen (sonst ``None``)."""
    kind, ref = split_key(key)
    if kind == GUEST_COMPANION:
        return _companion_guest(registration, ref)
    guest = _guest_of(registration) if registration else None
    return guest if guest and guest["key"] == key else None


async def _registration(db, event: dict, user_id: str) -> dict | None:
    return await db.event_registrations.find_one({"event_id": event["id"], "user_id": user_id}, GUEST_FIELDS)


async def _registration_for_key(db, event: dict, key: str) -> dict | None:
    kind, ref = split_key(key)
    if kind == GUEST_USER:
        return await _registration(db, event, ref)
    if kind == GUEST_DOOR:
        return await db.event_registrations.find_one({"event_id": event["id"], "id": ref, "walk_in": True}, GUEST_FIELDS)
    if kind == GUEST_COMPANION:
        return await db.event_registrations.find_one({"event_id": event["id"], "companions.id": ref}, GUEST_FIELDS)
    return None


async def _with_tags(db, rows: list[dict]) -> list[dict]:
    """Gleiche Namen unterscheidbar machen (Fabian, 29.11.): Anfangsbuchstabe des Nachnamens, sonst der Benutzername,
    an der Tür „an der Tür“ - nie eine Mail-Adresse. Bleibt es gleich, zählt eine Nummer weiter."""
    groups: dict[str, list[dict]] = {}
    for row in rows:
        groups.setdefault(_normalized(row["name"]), []).append(row)
    twins = [row for group in groups.values() if len(group) > 1 for row in group]
    ids = sorted({row["user_id"] for row in twins if row.get("user_id") and row["kind"] != GUEST_COMPANION})
    users = {}
    if ids:
        users = {user["id"]: user for user in await db.users.find(
            {"id": {"$in": ids}}, {"_id": 0, "id": 1, "username": 1, "last_name": 1}).to_list(len(ids))}
    for row in twins:
        if row["kind"] == GUEST_COMPANION:
            continue
        user = users.get(row.get("user_id") or "") or {}
        last = str(user.get("last_name") or "").strip()
        if row["kind"] == GUEST_DOOR:
            row["tag"] = "an der Tür"
        elif last:
            row["tag"] = f"{last[0].upper()}."
        elif user.get("username"):
            row["tag"] = f"@{user['username']}"
    still: dict[str, list[dict]] = {}
    for row in twins:
        still.setdefault(_normalized(f"{row['name']} {row.get('tag') or ''}"), []).append(row)
    for group in still.values():
        if len(group) > 1:
            for number, row in enumerate(sorted(group, key=lambda item: item["key"]), 1):
                row["tag"] = f"{row.get('tag') or ''} {number}".strip()
    return rows


async def guests(db, event: dict) -> list[dict]:
    """Wer Striche bekommen kann: Angemeldete (angemeldet oder eingecheckt), mit Konto oder an der Tür, und ihre
    Begleitpersonen mit Namen (#2615) - jede mit eigener Kachel und Liste, sie zahlen selbst. Nach Namen."""
    from services.event_companions import companions_of

    rows = await db.event_registrations.find(
        {"event_id": event["id"], "status": {"$in": list(ELIGIBLE_STATUSES)}, "anonymized_at": None}, GUEST_FIELDS,
    ).to_list(5000)
    out = [guest for guest in (_guest_of(row) for row in rows) if guest]
    out += [guest for row in rows for guest in (_companion_guest(row, item["id"]) for item in companions_of(row)) if guest]
    out = await _with_tags(db, out)
    return sorted(out, key=lambda guest: (_normalized(guest["name"]), guest.get("tag") or "", guest["key"]))


async def _guest(db, event: dict, key: str) -> dict:
    """Ein Gast, der gerade Striche bekommen kann - sonst 403 (nicht dabei, Warteliste, abgemeldet, Konto gelöscht)."""
    registration = await _registration_for_key(db, event, key)
    guest = _guest_for_key(registration, key) if registration and registration.get("status") in ELIGIBLE_STATUSES else None
    if not guest:
        raise TallyError(403, NOT_HERE_TEXT)
    return guest


async def _guest_by_handle(db, event: dict, handle: str) -> dict:
    """Der Gast hinter der Kennung, die das Terminal kennt: ``r:<Anmeldung>`` oder ``c:<Begleitung>``."""
    text = str(handle or "")
    if not 2 < len(text) <= 140 or not text.startswith((HANDLE_PREFIX, COMPANION_HANDLE_PREFIX)):
        raise TallyError(400, "Unbekannter Gast.")
    if text.startswith(COMPANION_HANDLE_PREFIX):
        companion_id = text[len(COMPANION_HANDLE_PREFIX):]
        registration = await db.event_registrations.find_one({"event_id": event["id"], "companions.id": companion_id}, GUEST_FIELDS)
        guest = _companion_guest(registration, companion_id) if registration and registration.get("status") in ELIGIBLE_STATUSES else None
    else:
        registration = await db.event_registrations.find_one({"event_id": event["id"], "id": text[len(HANDLE_PREFIX):]}, GUEST_FIELDS)
        guest = _guest_of(registration) if registration and registration.get("status") in ELIGIBLE_STATUSES else None
    if not guest:
        raise TallyError(403, NOT_HERE_TEXT)
    return guest


async def eligibility(db, event: dict, user: dict | None) -> tuple[bool, str | None]:
    if not user or not user.get("id"):
        return False, "login"
    registration = await _registration(db, event, user["id"])
    status = (registration or {}).get("status")
    if status in ELIGIBLE_STATUSES and not (registration or {}).get("walk_in") and not (registration or {}).get("anonymized_at"):
        return True, None
    if status in ("waitlist", "cancelled", "no_show"):
        return False, status
    return False, "not_registered"


# ---------------------------------------------------------------- Summen

async def _marks(db, event_id: str, *, keys: list[str] | None = None, active_only: bool = True) -> list[dict]:
    query: dict = {"event_id": event_id}
    if keys is not None:
        query["guest_key"] = {"$in": keys}
    if active_only:
        query["revoked_at"] = None
    return await db.event_tally_marks.find(query, {"_id": 0}).sort([("created_at", 1)]).to_list(50000)


def _totals(marks: list[dict]) -> dict[str, dict]:
    sums: dict[str, dict] = {}
    for mark in marks:
        entry = sums.setdefault(mark["guest_key"], {"total_cents": 0, "count": 0})
        entry["total_cents"] += int(mark.get("price_cents") or 0)
        entry["count"] += 1
    return sums


async def _payments(db, event_id: str, keys: list[str] | None = None) -> dict[str, dict]:
    query: dict = {"event_id": event_id}
    if keys is not None:
        query["guest_key"] = {"$in": keys}
    rows = {row["guest_key"]: row async for row in db.event_tally_payments.find(query, {"_id": 0})}
    for row in rows.values():
        # Die Summe kommt aus den Zahlungen (Teil 3) - nie aus einem alten Abbild.
        row["paid_cents"] = paid_sum(row)
    return rows


async def _guest_total(db, event_id: str, key: str) -> int:
    return _totals(await _marks(db, event_id, keys=[key])).get(key, {}).get("total_cents", 0)


# ---------------------------------------------------------------- Ansichten

def _mark_view(mark: dict, *, can_revoke: bool = False, images: dict | None = None) -> dict:
    return {"id": mark["id"], "drink_id": mark.get("drink_id"), "drink_name": mark.get("drink_name") or "",
            "price_cents": int(mark.get("price_cents") or 0), "created_at": mark.get("created_at"),
            "via": mark.get("created_via"), "via_label": VIA_LABELS.get(mark.get("created_via"), ""), "can_revoke": can_revoke,
            "drink_image_url": (images or {}).get(mark.get("drink_id"))}


async def public_view(db, event: dict, user: dict | None) -> dict | None:
    """Die Strichliste auf der Event-Seite: Getränke für alle, die eigene Liste mit Summe nur für die Person selbst.
    ``None``, wenn das Event keine Strichliste hat - dann sieht die Seite aus wie vorher."""
    doc = await tally_doc(db, event["id"])
    if not is_enabled(doc):
        return None
    ok, reason = await eligibility(db, event, user)
    status = _status(doc)
    state, window_text = window(event, now_utc())
    if status == "open" and state != "after":
        # Bestand (#2655): beim Öffnen (Event-Seite, Handy, App) frisch, wenn älter als eine Minute - nach dem Ende nicht mehr.
        doc = await event_tally_stock.fresh_on_open(db, doc)
    usable = ok and status == "open" and state == "open" and event.get("status") != "cancelled"
    view = {"enabled": True, "status": status, "status_label": STATUS_LABELS[status], "drinks": _active_drinks(doc, await _public_levels(db, doc)),
            "window": state, "window_text": window_text, "can_mark": usable,
            "reason": None if ok else reason, "reason_text": "" if ok else REASON_TEXTS.get(reason or "", ""), "guests": []}
    if ok:
        key = guest_key(GUEST_USER, user["id"])
        marks = await _marks(db, event["id"], keys=[key])
        payment = (await _payments(db, event["id"], [key])).get(key) or {}
        total = sum(int(mark.get("price_cents") or 0) for mark in marks)
        waiting = await account.cents_of(db, key)
        # Auf einer offenen Liste zählt der Stand vom letzten Mal schon mit - er kommt mit dem ersten Strich oder Geld herein.
        pending = 0 if is_closed(doc) else waiting
        images = _drink_images(doc)
        sums_of = account.moved(payment_entries(payment))
        view["guests"] = [{
            "key": key, "kind": GUEST_USER, "self": True, "name": "", "count": len(marks),
            **pay_state(total, int(payment.get("paid_cents") or 0) + pending),
            "carry_cents": _carry_cents(payment) + pending, "account_cents": waiting - pending,
            "moved_cents": sums_of["debt_out"] - sums_of["credit_out"], "invoiced_cents": sums_of["invoiced"],
            "invoice": _own_invoice((await _invoices(db, {key: payment})).get(key)),
            # Zurücknehmen am Handy nur, was die Person selbst am Handy gesetzt hat - nie Terminal oder Verwaltung.
            "marks": [_mark_view(mark, can_revoke=usable and mark.get("created_via") == VIA_WEB, images=images) for mark in reversed(marks[-50:])],
            # Eigene Zahlungen: zurücknehmen nur, was die Person selbst am Handy eingetragen hat.
            "payments": [_own_payment(entry, can_revoke=usable and entry.get("via") == VIA_WEB)
                         for entry in reversed(_active_entries(payment_entries(payment))[-50:])],
        }]
    return view


def _carry_cents(payment: dict | None) -> int:
    """Was auf dieser Liste vom letzten Mal dazukam: positiv Guthaben, negativ noch offen."""
    sums = account.moved(payment_entries(payment))
    return sums["credit_in"] - sums["debt_in"]


def _own_invoice(invoice: dict | None) -> dict | None:
    """Die Rechnung für die Person selbst: Nummer und Stand - ohne Vermerke der Verwaltung."""
    return {key: invoice[key] for key in ("ref", "label", "paid")} if invoice else None


def _own_payment(entry: dict, *, can_revoke: bool) -> dict:
    """Eine Zahlung für die Person selbst - ohne den Namen aus der Kasse."""
    return {"id": entry["id"], "cents": int(entry.get("cents") or 0), "payout": is_payout(entry), "paid_at": entry.get("paid_at"),
            "kind": entry.get("kind") or "cash",
            "via_label": account.KIND_LABELS.get(entry.get("kind")) or VIA_LABELS.get(entry.get("via"), "") or "Kasse", "can_revoke": can_revoke}


async def terminal_view(db, event: dict) -> dict:
    """Für das Terminal vor Ort: Event, Stand, Getränke und Namen - keine Summen, keine Konten. Außerhalb des Zeitfensters
    nur der Satz, wann es losgeht bzw. dass es vorbei ist."""
    doc = await tally_doc(db, event["id"])
    if not is_enabled(doc):
        raise TallyError(409, OFF_TEXT)
    status = _status(doc)
    state, text = window(event, now_utc())
    view = {"event": {"id": event["id"], "slug": event.get("slug"), "name": event.get("name") or ""},
            "status": status, "status_label": STATUS_LABELS[status], "window": state, "window_text": text,
            "drinks": [], "guests": []}
    if state == "open" and status == "open":
        # Bestand (#2655): beim Öffnen und bei jedem Nachladen frisch, wenn älter als eine Minute.
        doc = await event_tally_stock.fresh_on_open(db, doc)
        view["drinks"] = _active_drinks(doc, await _public_levels(db, doc))
        view["guests"] = [{"key": guest["handle"], "kind": guest["kind"], "name": guest["name"], "tag": guest.get("tag") or ""}
                          for guest in await guests(db, event)]
    return view


def _undo_until(mark: dict) -> datetime | None:
    created = _dt(mark.get("created_at"))
    return created + timedelta(seconds=TERMINAL_UNDO_SECONDS) if created else None


def _terminal_can_undo(mark: dict | None, link: dict, now: datetime) -> bool:
    until = _undo_until(mark or {})
    return bool(mark and not mark.get("revoked_at") and mark.get("created_via") == VIA_TERMINAL
                and mark.get("device_id") == link["id"] and until and now < until)


def _terminal_mark(mark: dict) -> dict:
    return {"id": mark["id"], "drink_id": mark.get("drink_id"), "drink_name": mark.get("drink_name") or "",
            "price_cents": int(mark.get("price_cents") or 0), "created_at": mark.get("created_at"),
            "undo_until": (_undo_until(mark) or now_utc()).isoformat()}


async def terminal_guest(db, event: dict, link: dict, handle: str) -> dict:
    """Ein Gast am Terminal: nur der Name und - wenn dieses Terminal ihn vor weniger als zwei Minuten gesetzt hat - der
    letzte Strich zum Zurücknehmen."""
    doc = await tally_doc(db, event["id"])
    if not is_enabled(doc):
        raise TallyError(409, OFF_TEXT)
    _require_window(event)
    guest = await _guest_by_handle(db, event, handle)
    last = await _last_active(db, event["id"], guest["key"])
    undo = _terminal_mark(last) if _terminal_can_undo(last, link, now_utc()) and not is_closed(doc) else None
    return {"key": guest["handle"], "name": guest["name"], "last_mark": undo}


def _terminal_payment(entry: dict) -> dict:
    until = _dt(entry.get("paid_at")) or now_utc()
    return {"id": entry["id"], "cents": int(entry.get("cents") or 0), "paid_at": entry.get("paid_at"),
            "undo_until": (until + timedelta(seconds=TERMINAL_UNDO_SECONDS)).isoformat()}


def _terminal_can_undo_payment(entry: dict | None, link: dict, now: datetime) -> bool:
    paid = _dt((entry or {}).get("paid_at"))
    return bool(entry and paid and not entry.get("revoked_at") and entry.get("via") == VIA_TERMINAL
                and entry.get("device_id") == link["id"] and now < paid + timedelta(seconds=TERMINAL_UNDO_SECONDS))


async def terminal_cash(db, event: dict, link: dict, handle: str) -> dict:
    """„Geld einwerfen“ am Terminal: was bei dieser Person offen oder Guthaben ist - ohne das lässt sich nicht passend zahlen.
    Dazu die letzte Einzahlung an diesem Terminal, solange sie sich zurücknehmen lässt."""
    doc = await tally_doc(db, event["id"])
    if not is_enabled(doc):
        raise TallyError(409, OFF_TEXT)
    if is_closed(doc):
        raise TallyError(409, CLOSED_PAY_TEXT)
    _require_window(event)
    guest = await _guest_by_handle(db, event, handle)
    payment = (await _payments(db, event["id"], [guest["key"]])).get(guest["key"]) or {}
    last = next(iter(reversed(_active_entries(payment_entries(payment)))), None)
    return {"key": guest["handle"], "name": guest["name"], **await _balance(db, event["id"], guest["key"]),
            "last_payment": _terminal_payment(last) if _terminal_can_undo_payment(last, link, now_utc()) else None}


async def _balance(db, event_id: str, key: str) -> dict:
    """Offen und Guthaben eines Gasts samt Stand vom letzten Mal - mehr braucht niemand, der gerade zahlt."""
    payment = (await _payments(db, event_id, [key])).get(key)
    state = pay_state(await _guest_total(db, event_id, key), paid_sum(payment) + await account.cents_of(db, key))
    return {"balance_cents": state["balance_cents"], "overpaid_cents": state["overpaid_cents"]}


async def _last_active(db, event_id: str, key: str) -> dict | None:
    rows = await db.event_tally_marks.find({"event_id": event_id, "guest_key": key, "revoked_at": None},
                                           {"_id": 0}).sort([("created_at", -1)]).to_list(1)
    return rows[0] if rows else None


async def _names(db, ids) -> dict[str, str]:
    wanted = sorted({value for value in ids if value})
    if not wanted:
        return {}
    rows = await db.users.find({"id": {"$in": wanted}}, {"_id": 0, "id": 1, "display_name": 1, "username": 1, "anonymized_at": 1}).to_list(len(wanted))
    return {row["id"]: (GONE if row.get("anonymized_at") else row.get("display_name") or row.get("username") or "") for row in rows}


async def admin_view(db, event: dict, *, can_manage: bool = True) -> dict:
    """Für die Verwaltung: Einstellung, Getränke, je Gast Summe und „bezahlt“, Gesamtsummen und die Terminals.
    ``can_manage``: Turnierleitung (Getränke, Terminals, Korrekturen, Abschluss); Finanzen allein sieht und kassiert.
    Ein Bestand älter als eine Minute wird beim Öffnen frisch gelesen (#2655) - kurz abgewartet, sonst der alte Stand."""
    await event_tally_stock.fresh_on_open(db, await tally_doc(db, event["id"]))
    view = await _admin_data(db, event)
    state, window_text = window(event, now_utc())
    view.update({"window": state, "window_text": window_text, "can_manage": can_manage,
                 "terminals": await list_terminals(db, event) if can_manage else []})
    # Bestand (#2655): die Verwaltung sieht ihn genau - je Getränk aus Dolibarr gelesen, verfügbar, offen, fehlgeschlagen.
    doc = await tally_doc(db, event["id"]) or {}
    view["stock"] = await event_tally_stock.admin_fields(db, event["id"], doc)
    levels = await event_tally_stock.levels(db, doc)
    products = {drink["id"]: drink.get("product_id") for drink in doc.get("drinks") or [] if event_tally_stock.tracked(drink)}
    for drink in view["drinks"]:
        product_id = products.get(drink["id"])
        if product_id and int(product_id) in levels:
            drink["stock"] = levels[int(product_id)]
    return view


async def _admin_data(db, event: dict) -> dict:
    """Die Zahlen der Verwaltung ohne Anzeige-Texte - auch die Grundlage der CSV."""
    doc = await tally_doc(db, event["id"]) or {}
    marks = await _marks(db, event["id"])
    revoked = _totals([mark for mark in await _marks(db, event["id"], active_only=False) if mark.get("revoked_at")])
    sums = _totals(marks)
    payments = await _payments(db, event["id"])
    registered = {guest["key"]: guest for guest in await guests(db, event)}
    # Auch wer inzwischen abgesagt hat, aber Striche hat, steht da - der Name aus dem letzten Strich.
    names = {mark["guest_key"]: mark.get("guest_name") or "" for mark in marks}
    keys = set(registered) | set(sums) | {key for key, row in payments.items() if row.get("paid_cents")}
    people = await _names(db, [row.get("paid_by") for row in payments.values()] + [doc.get("closed_by")])
    accounts = await account.states(db, list(keys))
    invoices = await _invoices(db, payments)
    rows = []
    for key in keys:
        guest = registered.get(key)
        payment = payments.get(key) or {}
        total = sums.get(key, {})
        kind = key.partition(":")[0]
        entries = payment_entries(payment)
        cash = _cash_entries(entries)
        waiting = accounts.get(key, {}).get("cents", 0)
        pending = 0 if is_closed(doc) else waiting
        sums_of = account.moved(entries)
        rows.append({
            "key": key, "kind": kind, "kind_label": GUEST_KIND_LABELS.get(kind, ""),
            "name": (guest or {}).get("name") or names.get(key) or payment.get("guest_name") or "Teilnehmer",
            "tag": (guest or {}).get("tag") or "", "registered": bool(guest), "count": total.get("count", 0),
            "revoked_count": revoked.get(key, {}).get("count", 0),
            **pay_state(total.get("total_cents", 0), int(payment.get("paid_cents") or 0) + pending),
            "paid_at": payment.get("paid_at"), "paid_by_name": _payer(next(iter(reversed(cash)), {}), people),
            "payment_count": len([entry for entry in cash if not is_payout(entry)]),
            # Getränkekonto und Rechnung (#3328): was hereinkam, was weiterging, was auf einer Rechnung steht.
            "cash_cents": account.cash_cents(entries), "covered_cents": account.covered_cents(total.get("total_cents", 0), entries),
            "carry_cents": _carry_cents(payment) + pending, "account_cents": waiting - pending,
            "moved_cents": sums_of["debt_out"] - sums_of["credit_out"], "invoiced_cents": sums_of["invoiced"],
            "invoice": invoices.get(key),
        })
    rows.sort(key=lambda row: (_normalized(row["name"]), row["tag"], row["key"]))
    counts: dict[str, int] = {}
    for mark in marks:
        counts[mark.get("drink_id")] = counts.get(mark.get("drink_id"), 0) + 1
    from services.event_tally_images import admin_fields

    drinks = [{**_drink_public(drink), "active": drink.get("active", True), "source": drink.get("source") or SOURCE_MANUAL,
               "source_label": SOURCE_LABELS.get(drink.get("source") or SOURCE_MANUAL, ""), "product_id": drink.get("product_id"),
               "product_ref": drink.get("product_ref") or "", "price_taken_at": drink.get("price_taken_at"),
               "marks": counts.get(drink["id"], 0), **admin_fields(drink)} for drink in doc.get("drinks") or []]
    total_cents = sum(row["total_cents"] for row in rows)
    status = _status(doc)
    return {
        "enabled": is_enabled(doc), "status": status, "status_label": STATUS_LABELS[status],
        "closed_at": doc.get("closed_at"), "closed_by_name": people.get(doc.get("closed_by") or "", ""),
        "drinks": drinks, "guests": rows,
        "totals": {"total_cents": total_cents, "paid_cents": sum(row["covered_cents"] for row in rows),
                   "open_cents": sum(row["balance_cents"] for row in rows),
                   "invoiced_cents": sum(row["invoiced_cents"] for row in rows),
                   "moved_debt_cents": sum(max(row["moved_cents"], 0) for row in rows),
                   "moved_credit_cents": sum(max(-row["moved_cents"], 0) for row in rows),
                   # Guthaben: bezahlt, aber (noch) nicht vertrunken. ``cash_cents`` ist, was aus der Strichliste in der Kassa liegt.
                   "credit_cents": sum(row["overpaid_cents"] for row in rows),
                   "credit_guests": len([row for row in rows if row["overpaid_cents"]]),
                   "cash_cents": sum(row["cash_cents"] for row in rows),
                   "marks": len(marks), "guests": len([row for row in rows if row["count"]]),
                   "open_guests": len([row for row in rows if row["pay_status"] == "open"])},
    }


async def _invoices(db, payments: dict[str, dict]) -> dict[str, dict]:
    """Je Gast die letzte Rechnung zu dieser Liste mit ihrem Stand aus Dolibarr (#3328)."""
    from services.billing_orders import PAYMENT_STATE_LABELS, STATUS_LABELS

    last = {key: entry["id"] for key, row in payments.items() for entry in _active_entries(payment_entries(row))
            if entry.get("kind") == account.INVOICE}
    if not last:
        return {}
    orders = {order["registration_id"]: order async for order in db.billing_orders.find(
        {"kind": "tally", "registration_id": {"$in": list(last.values())}},
        {"_id": 0, "registration_id": 1, "status": 1, "note": 1, "invoice_ref": 1, "payment_state": 1})}
    out = {}
    for key, ref in last.items():
        order = orders.get(ref) or {}
        state = order.get("payment_state") if order.get("status") == "invoiced" else None
        out[key] = {"ref": order.get("invoice_ref") or "", "state": state or order.get("status") or "pending",
                    "label": PAYMENT_STATE_LABELS.get(state or "") or STATUS_LABELS.get(order.get("status") or "pending", ""),
                    "note": order.get("note") or "", "paid": state in ("paid", "paid_reduced", "overpaid")}
    return out


async def tally_overview(db) -> list[dict]:
    """Alle Events mit eingeschalteter Strichliste - für die Kasse (Finanzen), neueste zuerst, mit Summen."""
    docs = await db.event_tallies.find({"enabled": True}, {"_id": 0, "event_id": 1, "closed_at": 1}).to_list(500)
    ids = [doc["event_id"] for doc in docs]
    if not ids:
        return []
    events = {row["id"]: row for row in await db.events.find(
        {"id": {"$in": ids}}, {"_id": 0, "id": 1, "name": 1, "slug": 1, "start_date": 1, "status": 1}).to_list(len(ids))}
    marks = await db.event_tally_marks.find({"event_id": {"$in": ids}, "revoked_at": None},
                                            {"_id": 0, "event_id": 1, "guest_key": 1, "price_cents": 1}).to_list(200000)
    payments = await entries_by_guest(db, ids)
    stock = await event_tally_stock.overview_counts(db, ids)
    out = []
    for doc in docs:
        event = events.get(doc["event_id"])
        if not event:
            continue
        own = [mark for mark in marks if mark["event_id"] == event["id"]]
        sums = _totals(own)
        paid = payments.get(event["id"], {})
        total = sum(entry["total_cents"] for entry in sums.values())
        per_guest = {key: (sums.get(key, {}).get("total_cents", 0), paid.get(key, [])) for key in set(sums) | set(paid)}
        collected = sum(account.covered_cents(own_total, entries) for own_total, entries in per_guest.values())
        still_open = sum(max(own_total - sum(int(entry.get("cents") or 0) for entry in entries), 0) for own_total, entries in per_guest.values())
        out.append({**event, "closed": bool(doc.get("closed_at")), "total_cents": total, "paid_cents": collected,
                    "open_cents": still_open, "marks": len(own),
                    **stock.get(event["id"], {"stock_pending": 0, "stock_failed": 0})})
    return sorted(out, key=lambda row: row.get("start_date") or "", reverse=True)


async def admin_guest_marks(db, event: dict, key: str) -> dict:
    """Alle Striche eines Gasts mit Protokoll: wer wann über welchen Weg gesetzt und zurückgenommen hat."""
    split_key(key)
    rows = await _marks(db, event["id"], keys=[key], active_only=False)
    people = await _names(db, [row.get("created_by") for row in rows] + [row.get("revoked_by") for row in rows])
    doc = await tally_doc(db, event["id"])
    images = _drink_images(doc)
    marks = []
    for row in reversed(rows):
        marks.append({
            **_mark_view(row, can_revoke=not row.get("revoked_at"), images=images),
            "created_by_name": people.get(row.get("created_by") or "", ""), "device_label": row.get("device_label") or "",
            "note": row.get("note") or "", "after_close": bool(row.get("after_close")),
            "revoked_at": row.get("revoked_at"), "revoked_via_label": VIA_LABELS.get(row.get("revoked_via"), ""),
            "revoked_by_name": people.get(row.get("revoked_by") or "", ""), "revoked_device_label": row.get("revoked_device_label") or "",
            "revoke_reason": row.get("revoke_reason") or "",
        })
    active = [row for row in rows if not row.get("revoked_at")]
    payment = (await _payments(db, event["id"], [key])).get(key) or {}
    entries = payment_entries(payment)
    payers = await _names(db, [entry.get("paid_by") for entry in entries] + [entry.get("revoked_by") for entry in entries])
    waiting = await account.cents_of(db, key)
    pending = 0 if is_closed(doc) else waiting
    payments = [{
        "id": entry["id"], "cents": int(entry.get("cents") or 0), "payout": is_payout(entry), "paid_at": entry.get("paid_at"),
        "kind": entry.get("kind") or "cash", "kind_label": account.KIND_LABELS.get(entry.get("kind"), ""),
        "paid_by_name": _payer(entry, payers), "self_paid": bool(entry.get("via")), "revoked_at": entry.get("revoked_at"),
        "revoked_by_name": payers.get(entry.get("revoked_by") or "", "") or ("selbst" if entry.get("revoked_via") else ""),
        # Was vom letzten Mal hereinkam, gehört zur früheren Liste - hier gibt es nichts zu stornieren.
        "revoke_reason": entry.get("revoke_reason") or "", "can_revoke": not entry.get("revoked_at") and entry.get("kind") != account.CARRY_IN,
    } for entry in reversed(entries)]
    name = next((row.get("guest_name") for row in reversed(rows) if row.get("guest_name")), "") or payment.get("guest_name") or ""
    if not name:
        guest = _guest_for_key(await _registration_for_key(db, event, key), key)
        name = (guest or {}).get("name") or "Teilnehmer"
    return {"key": key, "name": name, "closed": is_closed(doc), "marks": marks, "payments": payments, "count": len(active),
            "revoked_count": len(rows) - len(active), "account_cents": waiting - pending, "carry_cents": _carry_cents(payment) + pending,
            **pay_state(sum(int(row.get("price_cents") or 0) for row in active), int(payment.get("paid_cents") or 0) + pending)}


# ---------------------------------------------------------------- Striche

async def _audit(db, action: str, actor_id: str | None, event: dict, data: dict) -> None:
    await db.audit_logs.insert_one({"id": new_id(), "action": action, "actor_id": actor_id, "target_id": event["id"],
                                    "data": data, "created_at": now_utc().isoformat()})


async def _add_mark(db, event: dict, guest: dict, drink_id: str, *, tap_id, via: str, actor_id: str | None,
                    device: dict | None = None, reason=None, admin: bool = False) -> tuple[dict, bool]:
    """Einen Strich setzen. Gibt (Strich, schon da) zurück - ``schon da``, wenn derselbe Tipp schon angekommen ist.
    Ob die Verwaltung einen Grund braucht, entscheidet der Stand unter der Sperre."""
    if event.get("status") == "cancelled" and not admin:
        raise TallyError(409, "Das Event ist abgesagt – Striche gehen nicht mehr.")
    tap = _tap(tap_id)
    try:
        async with _lock(db, event["id"]):
            doc = await tally_doc(db, event["id"])
            if not is_enabled(doc):
                raise TallyError(409, OFF_TEXT)
            closed = is_closed(doc)
            if closed and not admin:
                raise TallyError(409, CLOSED_TEXT)
            note = _reason(reason, required=closed) if admin else ""
            existing = await db.event_tally_marks.find_one({"event_id": event["id"], "tap_id": tap}, {"_id": 0})
            if existing:
                if existing.get("guest_key") != guest["key"] or existing.get("drink_id") != drink_id:
                    raise TallyError(409, "Dieser Tipp ist schon für etwas anderes angekommen – bitte neu laden.")
                return existing, True
            drink = _drink(doc, drink_id, allow_inactive=admin)
            if await db.event_tally_marks.count_documents({"event_id": event["id"], "guest_key": guest["key"], "revoked_at": None}) >= MARKS_PER_GUEST:
                raise TallyError(409, f"Mehr als {MARKS_PER_GUEST} Striche je Person gehen nicht – bitte bei der Verwaltung melden.")
            # Bestand (#2655): unter derselben Sperre - von zwei gleichzeitigen Tipps bekommt das letzte Stück nur einer.
            # Die Verwaltung trägt auch bei 0 nach (doch noch eine Kiste da).
            try:
                stock_plan = await event_tally_stock.plan_mark(db, doc, drink, admin=admin)
            except event_tally_stock.SoldOut as exc:
                raise TallyError(409, f"{drink.get('name') or 'Dieses Getränk'} ist ausverkauft.") from exc
            now = now_utc().isoformat()
            if not closed:
                await _pull_account(db, event, guest["key"], guest)
            mark = {
                "id": new_id(), "event_id": event["id"], "guest_key": guest["key"], "guest_kind": guest["kind"],
                "user_id": guest.get("user_id"), "guest_name": guest.get("name") or "", "registration_id": guest.get("registration_id"),
                "drink_id": drink["id"], "drink_name": drink.get("name") or "", "price_cents": int(drink.get("price_cents") or 0),
                "product_id": drink.get("product_id"), "source": drink.get("source") or SOURCE_MANUAL,
                "tap_id": tap, "created_at": now, "created_via": via, "created_by": actor_id,
                "device_id": (device or {}).get("id"), "device_label": (device or {}).get("note") or "",
                "note": note, "after_close": closed,
                "revoked_at": None, "revoked_by": None, "revoked_via": None, "revoked_device_id": None,
                "revoked_device_label": "", "revoke_reason": "",
            }
            if stock_plan:
                # Bestand (#2655): der Plan steht im selben Schreibvorgang wie der Strich - stirbt der Prozess vor dem
                # Vormerken, holt der Abgleich im Job die Buchung damit nach (``event_tally_stock.reconcile``).
                mark["stock_plan"] = stock_plan
                mark[event_tally_stock.OUT_OPEN] = True   # löscht queue_mark; bleibt er stehen, merkt der Abgleich vor
            try:
                await db.event_tally_marks.insert_one(dict(mark))
            except DuplicateKeyError:
                # Derselbe Tipp kam zweimal gleichzeitig an (zwei Prozesse) - der erste zählt.
                logger.info("Event %s: Tipp doppelt angekommen", log_safe(event["id"]))
                return (await db.event_tally_marks.find_one({"event_id": event["id"], "tap_id": tap}, {"_id": 0})) or mark, True
            if stock_plan:
                # Gebucht wird im Job (Ausgangs-Warteschlange) - Terminal und Handy warten nie auf Dolibarr.
                await event_tally_stock.queue_mark(db, event, mark, stock_plan)
    except MutationLockBusy as exc:
        raise TallyError(409, BUSY_TEXT) from exc
    if admin:
        await _audit(db, "event.tally.mark_add", actor_id, event,
                     {"mark_id": mark["id"], "guest_key": guest["key"], "drink": mark["drink_name"], "cents": mark["price_cents"],
                      "after_close": closed, "reason": note})
    return mark, False


async def _revoke(db, event: dict, mark_id: str, *, via: str, actor_id: str | None, check, device: dict | None = None,
                  reason=None, admin: bool = False) -> dict:
    try:
        async with _lock(db, event["id"]):
            doc = await tally_doc(db, event["id"])
            mark = await db.event_tally_marks.find_one({"id": mark_id, "event_id": event["id"]}, {"_id": 0})
            if not mark:
                raise TallyError(404, "Diesen Strich gibt es nicht.")
            await check(mark)
            if mark.get("revoked_at"):
                return mark
            closed = is_closed(doc)
            if closed and not admin:
                raise TallyError(409, CLOSED_TEXT)
            payment = (await _payments(db, event["id"], [mark["guest_key"]])).get(mark["guest_key"])
            if account.moved(payment_entries(payment))["invoiced"]:
                raise TallyError(409, ON_INVOICE_TEXT)
            text = _reason(reason, required=closed) if admin else ""
            fields = {"revoked_at": now_utc().isoformat(), "revoked_by": actor_id, "revoked_via": via,
                      "revoked_device_id": (device or {}).get("id"), "revoked_device_label": (device or {}).get("note") or "",
                      "revoke_reason": text}
            if mark.get("stock_plan"):
                # Bestand (#2655): im selben Schreibvorgang wie die Rücknahme - löscht queue_revoke, sonst der Abgleich.
                fields[event_tally_stock.BACK_OPEN] = True
            changed = await db.event_tally_marks.update_one({"id": mark_id, "revoked_at": None}, {"$set": fields})
            mark.update(fields)
            if changed.modified_count:
                # Bestand (#2655): Gegenbuchung nur, wenn der Strich gebucht war - sonst fällt seine Abbuchung weg.
                await event_tally_stock.queue_revoke(db, event, mark)
    except MutationLockBusy as exc:
        raise TallyError(409, BUSY_TEXT) from exc
    if admin:
        await _audit(db, "event.tally.mark_revoke", actor_id, event,
                     {"mark_id": mark_id, "guest_key": mark.get("guest_key"), "cents": mark.get("price_cents"),
                      "after_close": closed, "reason": text})
    return mark


async def mark_self(db, event: dict, user: dict, drink_id: str, tap_id, key: str | None = None) -> dict:
    """Am Handy: einen Strich für sich selbst setzen - im Zeitfenster des Events. Begleitpersonen (#2615) folgen."""
    own = guest_key(GUEST_USER, user["id"])
    if key not in (None, "", own):
        raise TallyError(403, "Striche setzt du hier nur für dich selbst.")
    ok, reason = await eligibility(db, event, user)
    if not ok:
        raise TallyError(403, REASON_TEXTS.get(reason or "", REASON_TEXTS["not_registered"]))
    _require_window(event)
    guest = await _guest(db, event, own)
    mark, again = await _add_mark(db, event, guest, drink_id, tap_id=tap_id, via=VIA_WEB, actor_id=user["id"])
    return {"mark": _mark_view(mark, can_revoke=mark.get("created_via") == VIA_WEB), "duplicate": again,
            "tally": await public_view(db, event, user)}


async def revoke_self(db, event: dict, user: dict, mark_id: str) -> dict:
    """Am Handy: einen eigenen, am Handy gesetzten Strich zurücknehmen - im Zeitfenster, bis die Liste zu ist.
    Striche vom Terminal und Korrekturen der Verwaltung nimmt nur die Verwaltung zurück."""
    async def check(mark):
        if mark.get("user_id") != user["id"] or mark.get("guest_kind") != GUEST_USER:
            raise TallyError(403, "Zurücknehmen kannst du nur deine eigenen Striche.")
        if mark.get("created_via") != VIA_WEB:
            raise TallyError(403, "Diesen Strich hast du nicht am Handy gesetzt – zurücknehmen kann ihn nur die Verwaltung.")

    _require_window(event)
    await _revoke(db, event, mark_id, via=VIA_WEB, actor_id=user["id"], check=check)
    return {"ok": True, "tally": await public_view(db, event, user)}


async def mark_terminal(db, event: dict, link: dict, handle: str, drink_id: str, tap_id) -> dict:
    """Am Terminal: Name antippen, Getränk wählen. Nur diese Antwort nennt kurz die Summe dieses Gasts."""
    _require_window(event)
    guest = await _guest_by_handle(db, event, handle)
    mark, again = await _add_mark(db, event, guest, drink_id, tap_id=tap_id, via=VIA_TERMINAL, actor_id=None, device=link)
    return {"mark": _terminal_mark(mark), "duplicate": again, "guest": {"key": guest["handle"], "name": guest["name"]},
            "total_cents": await _guest_total(db, event["id"], guest["key"]), **await _balance(db, event["id"], guest["key"])}


async def revoke_terminal(db, event: dict, link: dict, mark_id: str) -> dict:
    """Am Terminal: nur Striche dieses Terminals und nur zwei Minuten nach dem Setzen. Keine Summe in der Antwort."""
    async def check(mark):
        if mark.get("device_id") != link["id"] or mark.get("created_via") != VIA_TERMINAL:
            raise TallyError(403, "Zurücknehmen geht hier nur für Striche, die an diesem Terminal gesetzt wurden.")
        if mark.get("revoked_at"):
            return
        if not _terminal_can_undo(mark, link, now_utc()):
            raise TallyError(409, "Am Terminal geht Zurücknehmen nur gleich nach dem Tippen – jetzt am Handy oder bei der Verwaltung.")

    _require_window(event)
    await _revoke(db, event, mark_id, via=VIA_TERMINAL, actor_id=None, check=check, device=link)
    return {"ok": True}


async def admin_add_mark(db, event: dict, me: dict, key: str, drink_id: str, reason: str = "", tap_id=None) -> dict:
    """Korrektur der Verwaltung: einen Strich nachtragen - jederzeit, nach dem Abschluss nur mit Grund."""
    guest = _guest_for_key(await _registration_for_key(db, event, key), key)
    if not guest:
        raise TallyError(404, "Diese Person ist bei diesem Event nicht (mehr) angemeldet.")
    await _add_mark(db, event, guest, drink_id, tap_id=tap_id, via=VIA_ADMIN, actor_id=me["id"], reason=reason, admin=True)
    return await admin_guest_marks(db, event, key)


async def admin_revoke_mark(db, event: dict, me: dict, mark_id: str, reason: str = "") -> dict:
    async def check(_mark):
        return None

    mark = await _revoke(db, event, mark_id, via=VIA_ADMIN, actor_id=me["id"], check=check, reason=reason, admin=True)
    return await admin_guest_marks(db, event, mark["guest_key"])


# ---------------------------------------------------------------- Bezahlt

async def _paid_guest(db, event: dict, key: str) -> tuple[str, str, dict | None]:
    """Nur Gäste, die es bei diesem Event gibt (Anmeldung oder Striche)."""
    kind, ref = split_key(key)
    # Schlüssel und Anmeldung müssen zusammenpassen wie in ``_guest`` (Nachprüfung B): „user:walkin:…“ ist kein Gast, eine
    # Begleitung einer fremden Anmeldung auch nicht.
    guest = _guest_for_key(await _registration_for_key(db, event, key), key)
    if not guest and not await db.event_tally_marks.count_documents({"event_id": event["id"], "guest_key": key}):
        raise TallyError(404, "Diesen Gast gibt es bei diesem Event nicht.")
    return kind, ref, guest


async def _save_payments(db, event: dict, key: str, kind: str, ref: str, guest: dict | None, existing: dict,
                         entries: list[dict], now: str) -> None:
    """Die Zahlungen eines Gasts in einem Schreibvorgang - mit der Summe und der letzten Zahlung als Abbild."""
    active = _active_entries(entries)
    last = next(iter(reversed(_cash_entries(entries))), {})
    name = (guest or {}).get("name") or ""
    user_id = ref if kind == GUEST_USER else (guest or {}).get("user_id") if kind == GUEST_COMPANION else None
    fields = {"entries": entries, "paid_cents": sum(int(entry.get("cents") or 0) for entry in active),
              "paid_at": last.get("paid_at"), "paid_by": last.get("paid_by"), "guest_kind": kind,
              "user_id": user_id or existing.get("user_id"),
              "registration_id": (guest or {}).get("registration_id") or existing.get("registration_id"), "updated_at": now}
    if not existing.get("anonymized_at"):
        # Ein geschwärzter Name bleibt geschwärzt.
        fields["guest_name"] = name or existing.get("guest_name") or ""
    await db.event_tally_payments.update_one(
        {"event_id": event["id"], "guest_key": key},
        {"$set": fields, "$setOnInsert": {"id": existing.get("id") or new_id(), "created_at": now}},
        upsert=True,
    )


async def _with_account(db, key: str, entries: list[dict], now: str) -> list[dict]:
    """Der Stand vom letzten Mal als eigene Zeile davor - unter ``account.lock`` aufrufen und gleich speichern."""
    state = (await account.states(db, [key])).get(key)
    return entries + [account.entry_in(state, now)] if state else entries


async def _pull_account(db, event: dict, key: str, guest: dict | None) -> None:
    """Mit dem ersten Strich kommt der Stand vom letzten Mal auf diese Liste. Unter der Sperre der Liste aufrufen."""
    if not account.has_account(key) or not await account.cents_of(db, key):
        return
    async with account.lock(db, key):
        existing = await db.event_tally_payments.find_one({"event_id": event["id"], "guest_key": key}, {"_id": 0}) or {}
        before = payment_entries(existing)
        now = now_utc().isoformat()
        entries = await _with_account(db, key, before, now)
        if len(entries) > len(before):
            await _save_payments(db, event, key, *split_key(key), guest, existing, entries, now)


async def set_paid(db, event: dict, me: dict, key: str, *, paid: bool, amount_cents: int | None = None) -> dict:
    """„bezahlt“ abhaken (Teil 3): eine neue Zahlung über den Rest bis zu dem Betrag, den die Kasse gesehen und kassiert hat
    (``amount_cents``, sonst die aktuelle Summe). Ist das schon bezahlt (Doppeltipp, zweite Kasse), kommt keine Zahlung dazu.
    Kommt danach ein Strich dazu, ist der Gast wieder offen - mit dem Rest. „Haken weg“ storniert nur die letzte Zahlung."""
    kind, ref, guest = await _paid_guest(db, event, key)
    audit = None
    try:
        async with _lock(db, event["id"]):
            if paid and not is_closed(await tally_doc(db, event["id"])):
                await _pull_account(db, event, key, guest)
            total = await _guest_total(db, event["id"], key)
            existing = await db.event_tally_payments.find_one({"event_id": event["id"], "guest_key": key}, {"_id": 0}) or {}
            entries = payment_entries(existing)
            already = sum(int(entry.get("cents") or 0) for entry in _active_entries(entries))
            now = now_utc().isoformat()
            if paid:
                target = total if amount_cents is None else int(amount_cents)
                if target <= 0 and already >= 0:
                    raise TallyError(400, "Ohne Striche gibt es nichts zu bezahlen.")
                if target > PRICE_MAX_CENTS * MARKS_PER_GUEST:
                    raise TallyError(400, "Der Betrag ist unrealistisch hoch.")
                if target > already:
                    entry = {"id": new_id(), "cents": target - already, "paid_at": now, "paid_by": me["id"],
                             "revoked_at": None, "revoked_by": None, "revoke_reason": ""}
                    entries.append(entry)
                    audit = ("event.tally.paid", {"guest_key": key, "payment_id": entry["id"], "cents": entry["cents"],
                                                  "paid_cents": target, "total_cents": total})
            else:
                last = next(iter(reversed(_cash_entries(entries))), None)
                if last and is_payout(last):
                    # Das Geld ist schon draußen: der Haken darf die Auszahlung nicht still zurückholen.
                    raise TallyError(409, "Zuletzt wurde Guthaben ausgezahlt – bitte die passende Zeile unter „Kasse“ stornieren.")
                if last:
                    _require_covered(entries, last)
                    last.update({"revoked_at": now, "revoked_by": me["id"], "revoke_reason": ""})
                    audit = ("event.tally.unpaid", {"guest_key": key, "payment_id": last["id"], "cents": int(last.get("cents") or 0),
                                                    "paid_cents": already - int(last.get("cents") or 0), "total_cents": total})
            if audit:
                await _save_payments(db, event, key, kind, ref, guest, existing, entries, now)
    except MutationLockBusy as exc:
        raise TallyError(409, BUSY_TEXT) from exc
    if audit:
        await _audit(db, audit[0], me["id"], event, audit[1])
    return await admin_guest_marks(db, event, key)


def _require_covered(entries: list[dict], entry: dict) -> None:
    """Eine Zahlung, aus der schon Guthaben ausgezahlt oder mitgenommen wurde, lässt sich erst danach stornieren."""
    sums = account.moved([row for row in entries if row.get("id") != entry.get("id")])
    if sums["cash"] + sums["credit_in"] - sums["credit_out"] < 0:
        if sums["credit_out"]:
            raise TallyError(409, "Davon ging schon Guthaben auf die nächste Liste – bitte zuerst diesen Übertrag stornieren.")
        raise TallyError(409, "Davon wurde schon Guthaben ausgezahlt – bitte zuerst die Auszahlung stornieren.")


def _pay_in_cents(cents) -> int:
    if not 0 < int(cents) <= PAY_IN_MAX_CENTS:
        raise TallyError(400, f"Betrag: über 0 und höchstens {PAY_IN_MAX_CENTS // 100} € auf einmal.")
    return int(cents)


async def pay_in(db, event: dict, me: dict, key: str, *, cents: int, tap_id=None) -> dict:
    """Ein freier Betrag in die Kassa: mitten am Abend, weniger oder mehr als offen ist. Was darüber liegt, ist Guthaben."""
    await _book_cash(db, event, key, _pay_in_cents(cents), tap_id, actor_id=me["id"])
    return await admin_guest_marks(db, event, key)


async def pay_out(db, event: dict, me: dict, key: str, *, cents: int, tap_id=None) -> dict:
    """Guthaben bar auszahlen - höchstens, was nach allen Strichen übrig ist."""
    if int(cents) <= 0:
        raise TallyError(400, "Bitte einen Betrag über 0 angeben.")
    await _book_cash(db, event, key, -int(cents), tap_id, actor_id=me["id"])
    return await admin_guest_marks(db, event, key)


async def pay_self(db, event: dict, user: dict, *, cents: int, tap_id=None) -> dict:
    """Am Handy: eigenes Geld, das gerade in die Kassa gekommen ist - nur für sich selbst, im Zeitfenster des Events."""
    ok, reason = await eligibility(db, event, user)
    if not ok:
        raise TallyError(403, REASON_TEXTS.get(reason or "", REASON_TEXTS["not_registered"]))
    _require_window(event)
    entry, again = await _book_cash(db, event, guest_key(GUEST_USER, user["id"]), _pay_in_cents(cents), tap_id,
                                    actor_id=user["id"], via=VIA_WEB)
    return {"payment": _own_payment(entry, can_revoke=entry.get("via") == VIA_WEB), "duplicate": again,
            "tally": await public_view(db, event, user)}


async def pay_terminal(db, event: dict, link: dict, handle: str, *, cents: int, tap_id=None) -> dict:
    """Am Terminal: Name antippen, Geld einwerfen, Betrag antippen. Die Antwort nennt, was danach offen oder Guthaben ist."""
    _require_window(event)
    guest = await _guest_by_handle(db, event, handle)
    entry, again = await _book_cash(db, event, guest["key"], _pay_in_cents(cents), tap_id, via=VIA_TERMINAL, device=link)
    return {"payment": _terminal_payment(entry), "duplicate": again, "guest": {"key": guest["handle"], "name": guest["name"]},
            **await _balance(db, event["id"], guest["key"])}


async def revoke_payment_self(db, event: dict, user: dict, payment_id: str) -> dict:
    """Am Handy vertippt: nur was die Person selbst am Handy eingetragen hat, bis die Liste zu ist."""
    def check(entry):
        if entry.get("via") != VIA_WEB or entry.get("paid_by") != user["id"]:
            raise TallyError(403, "Diese Zahlung hast du nicht am Handy eingetragen – zurücknehmen kann sie nur die Verwaltung.")

    _require_window(event)
    await _revoke_own_payment(db, event, guest_key(GUEST_USER, user["id"]), payment_id, check, via=VIA_WEB, actor_id=user["id"])
    return {"ok": True, "tally": await public_view(db, event, user)}


async def revoke_payment_terminal(db, event: dict, link: dict, handle: str, payment_id: str) -> dict:
    """Am Terminal vertippt: nur Einzahlungen dieses Terminals und nur zwei Minuten lang - wie bei den Strichen."""
    def check(entry):
        if entry.get("via") != VIA_TERMINAL or entry.get("device_id") != link["id"]:
            raise TallyError(403, "Zurücknehmen geht hier nur für Geld, das an diesem Terminal eingetragen wurde.")
        if not entry.get("revoked_at") and not _terminal_can_undo_payment(entry, link, now_utc()):
            raise TallyError(409, "Am Terminal geht Zurücknehmen nur gleich nach dem Tippen – jetzt bei der Verwaltung.")

    _require_window(event)
    guest = await _guest_by_handle(db, event, handle)
    await _revoke_own_payment(db, event, guest["key"], payment_id, check, via=VIA_TERMINAL, device=link)
    return {"ok": True}


async def _revoke_own_payment(db, event: dict, key: str, payment_id: str, check, *, via: str, actor_id: str | None = None,
                              device: dict | None = None) -> None:
    kind, ref, guest = await _paid_guest(db, event, key)
    try:
        async with _lock(db, event["id"]):
            if is_closed(await tally_doc(db, event["id"])):
                raise TallyError(409, CLOSED_TEXT)
            existing = await db.event_tally_payments.find_one({"event_id": event["id"], "guest_key": key}, {"_id": 0}) or {}
            entries = payment_entries(existing)
            entry = next((row for row in entries if row.get("id") == payment_id), None)
            if not entry:
                raise TallyError(404, "Diese Zahlung gibt es nicht.")
            check(entry)
            if entry.get("revoked_at"):
                return
            _require_covered(entries, entry)
            now = now_utc().isoformat()
            entry.update({"revoked_at": now, "revoked_by": actor_id, "revoked_via": via, "revoke_reason": ""})
            await _save_payments(db, event, key, kind, ref, guest, existing, entries, now)
    except MutationLockBusy as exc:
        raise TallyError(409, BUSY_TEXT) from exc
    await _audit(db, "event.tally.payment_revoke", actor_id, event,
                 {"guest_key": key, "payment_id": payment_id, "cents": int(entry.get("cents") or 0), "reason": "", "via": via,
                  "device_id": (device or {}).get("id")})


def _require_bookable(entries: list[dict], cents: int, already: int, total: int) -> None:
    if cents < 0 and -cents > already - total:
        raise TallyError(409, f"So viel Guthaben ist nicht da – es sind {_euro(max(already - total, 0))} €.")
    if cents > 0 and already >= total and account.moved(entries)["invoiced"]:
        raise TallyError(409, "Für diese Person gibt es schon eine Rechnung – die Zahlung bitte in Dolibarr auf die Rechnung buchen.")
    if already + cents > PRICE_MAX_CENTS * MARKS_PER_GUEST:
        raise TallyError(400, "Der Betrag ist unrealistisch hoch.")


async def sold_by_guest(db, event_id: str, sale: dict | None) -> dict[str, int]:
    """Wie viel je Gast schon auf dem Barverkauf steht. Ist später weniger davon gedeckt (Zahlung oder Strich storniert), darf das
    Abrechnen daraus weder eine Rechnung noch einen Übertrag machen - es wäre derselbe Umsatz ein zweites Mal (#3328)."""
    sale = sale or {}
    if "covered" in sale:
        return {row["key"]: int(row["cents"]) for row in sale["covered"]}
    booked = str(sale.get("booked_at") or "")
    if not booked:
        return {}

    def then(row: dict, since: str) -> bool:
        return str(row.get(since) or "") <= booked and (not row.get("revoked_at") or str(row["revoked_at"]) > booked)

    # Belege von vor #3328 kennen nur ihren Zeitpunkt: den Stand von damals nachrechnen.
    totals = _totals([mark for mark in await _marks(db, event_id, active_only=False) if then(mark, "created_at")])
    sold = {}
    for key, payment in (await _payments(db, event_id)).items():
        entries = [{**entry, "revoked_at": None} for entry in payment_entries(payment) if then(entry, "paid_at")]
        sold[key] = account.covered_cents(totals.get(key, {}).get("total_cents", 0), entries)
    return sold


async def _held_credit(db, event_id: str, key: str, entries: list[dict], total: int, sale: dict | None) -> int:
    """Guthaben, das nicht weiterwandern darf: Es steht schon auf dem Barverkauf, weil erst danach storniert wurde (#3328)."""
    credit = sum(int(entry.get("cents") or 0) for entry in _active_entries(entries)) - total
    if credit <= 0 or not sale:
        return 0
    sold = (await sold_by_guest(db, event_id, sale)).get(key, 0)
    return max(0, min(credit, sold - account.covered_cents(total, entries)))


async def _book_cash(db, event: dict, key: str, cents: int, tap_id, *, actor_id: str | None = None, via: str | None = None,
                     device: dict | None = None) -> tuple[dict, bool]:
    """Eine Ein- oder Auszahlung als Zeile. ``tap_id`` wie bei den Strichen: ein Doppeltipp bucht nur einmal. Mit ``via``
    trägt die Person selbst ein - dann nur, solange die Liste offen ist. Gibt (Zeile, schon da) zurück."""
    if via and event.get("status") == "cancelled":
        raise TallyError(409, "Das Event ist abgesagt – bezahlt wird bei der Verwaltung.")
    kind, ref, guest = await _paid_guest(db, event, key)
    tap = _tap(tap_id)
    closed = not via and is_closed(await tally_doc(db, event["id"]) or {})
    try:
        async with account.sale_lock(db, event["id"], account.LOCK_WAIT) if closed else nullcontext(), _lock(db, event["id"]):
            doc = await tally_doc(db, event["id"]) or {}
            if via:
                if not is_enabled(doc):
                    raise TallyError(409, OFF_TEXT)
                if is_closed(doc):
                    raise TallyError(409, CLOSED_PAY_TEXT)
            elif is_closed(doc) and not closed:
                raise TallyError(409, BUSY_TEXT)   # gerade erst abgeschlossen - ohne die Sperre des Barverkaufs geht es nicht weiter
            existing = await db.event_tally_payments.find_one({"event_id": event["id"], "guest_key": key}, {"_id": 0}) or {}
            entries = payment_entries(existing)
            earlier = next((entry for entry in entries if entry.get("tap_id") == tap), None)
            if earlier and int(earlier.get("cents") or 0) != cents:
                raise TallyError(409, "Dieser Tipp ist schon für etwas anderes angekommen – bitte neu laden.")
            if not earlier:
                now = now_utc().isoformat()
                # Der Stand vom letzten Mal kommt mit dem Geld herein - auch auf einer abgeschlossenen Liste (Auszahlen zwischendurch).
                before = entries
                async with account.lock(db, key):
                    entries = await _with_account(db, key, before, now)
                    already, total = sum(int(row.get("cents") or 0) for row in _active_entries(entries)), await _guest_total(db, event["id"], key)
                    _require_bookable(entries, cents, already, total)
                    held = await _held_credit(db, event["id"], key, before, total, doc.get("sale"))
                    entry = {"id": new_id(), "tap_id": tap, "cents": cents, "paid_at": now, "paid_by": actor_id,
                             "revoked_at": None, "revoked_by": None, "revoke_reason": ""}
                    if via:
                        entry.update({"via": via, "device_id": (device or {}).get("id"), "device_label": (device or {}).get("note") or ""})
                    entries.append(entry)
                    rest = total - already - cents
                    if rest < 0 and doc.get("settled_at") and is_closed(doc) and account.has_account(key):
                        # Schon abgerechnet: was übrig bleibt, geht gleich wieder aufs Getränkekonto.
                        free = -rest - max(0, held + min(cents, 0))   # ausgezahlt wird zuerst, was hierbleiben muss
                        if free > 0:
                            entries.append(account.entry_out(-free, [], now, actor_id))
                    await _save_payments(db, event, key, kind, ref, guest, existing, entries, now)
    except MutationLockBusy as exc:
        raise TallyError(409, BUSY_TEXT) from exc
    if earlier:
        return earlier, True
    await _audit(db, "event.tally.payout" if cents < 0 else "event.tally.pay_in", actor_id, event,
                 {"guest_key": key, "payment_id": entry["id"], "cents": cents, "paid_cents": already + cents, "total_cents": total,
                  **({"via": via, "device_id": entry["device_id"]} if via else {})})
    return entry, False


async def add_door_guest(db, event: dict, me: dict, name: str) -> dict:
    """Wer ohne Anmeldung dazukommt: derselbe Weg wie „Person an der Tür hinzufügen“ (#2127) - gleich mit Kachel und Liste.
    Steht der Name schon da, sagt die Seite das vorher; zwei gleiche Namen unterscheidet ``_with_tags``."""
    from services.event_lead import LeadError, add_walk_in

    doc = await tally_doc(db, event["id"])
    if not is_enabled(doc):
        raise TallyError(409, OFF_TEXT)
    if is_closed(doc):
        raise TallyError(409, "Die Strichliste ist abgeschlossen – zum Hinzufügen erst wieder öffnen.")
    clean = _clean_text(name, low=NAME_MIN, high=NAME_MAX, what="Name")
    try:
        row = await add_walk_in(db, event, me, display_name=clean)
    except LeadError as exc:
        raise TallyError(exc.status, exc.detail) from exc
    return {**await admin_view(db, event), "guest_key": guest_key(GUEST_DOOR, row["id"])}


async def revoke_payment(db, event: dict, me: dict, key: str, payment_id: str, reason: str = "") -> dict:
    """Eine bestimmte Zahlung stornieren (Teil 3) - etwa eine falsch abgehakte Teilzahlung. Sie bleibt mit Zeit, Person und
    Grund in der Liste stehen."""
    kind, ref, guest = await _paid_guest(db, event, key)
    note = _reason(reason, required=False)
    try:
        async with _lock(db, event["id"]):
            existing = await db.event_tally_payments.find_one({"event_id": event["id"], "guest_key": key}, {"_id": 0}) or {}
            entries = payment_entries(existing)
            entry = next((row for row in entries if row.get("id") == payment_id), None)
            if not entry:
                raise TallyError(404, "Diese Zahlung gibt es nicht.")
            if entry.get("revoked_at"):
                raise TallyError(409, "Diese Zahlung ist schon storniert.")
            now = now_utc().isoformat()
            stamp = {"revoked_at": now, "revoked_by": me["id"], "revoke_reason": note}
            if account.is_cash(entry):
                _require_covered(entries, entry)
                entry.update(stamp)
                await _save_payments(db, event, key, kind, ref, guest, existing, entries, now)
            else:
                async with account.lock(db, key):
                    problem = await event_tally_undo.problem(db, key, entry)
                    if problem:
                        raise TallyError(409, problem)
                    entry.update(stamp)
                    await _save_payments(db, event, key, kind, ref, guest, existing, entries, now)
    except MutationLockBusy as exc:
        raise TallyError(409, BUSY_TEXT) from exc
    await _audit(db, "event.tally.payment_revoke", me["id"], event,
                 {"guest_key": key, "payment_id": payment_id, "cents": int(entry.get("cents") or 0), "reason": note})
    return await admin_guest_marks(db, event, key)


# ---------------------------------------------------------------- Verwaltung

async def _store(db, event: dict, updates: dict, me: dict) -> dict:
    now = now_utc().isoformat()
    await db.event_tallies.update_one(
        {"event_id": event["id"]},
        {"$set": {**updates, "updated_at": now, "updated_by": me["id"]},
         "$setOnInsert": {"id": new_id(), "event_id": event["id"], "created_at": now}},
        upsert=True,
    )
    return await tally_doc(db, event["id"]) or {}


async def set_enabled(db, event: dict, me: dict, enabled: bool) -> dict:
    """An/aus je Event. Aus heißt: die Seite zeigt nichts mehr, Striche und Zahlungen bleiben gespeichert. Geschrieben wird
    nur der Schalter - nie die Getränke (Review #2634 S1: sonst überschriebe er ein gleichzeitig angelegtes Getränk)."""
    doc = await tally_doc(db, event["id"]) or {}
    if is_enabled(doc) != bool(enabled):
        await _store(db, event, {"enabled": bool(enabled)}, me)
        await _audit(db, "event.tally.enable" if enabled else "event.tally.disable", me["id"], event, {})
    return await admin_view(db, event)


async def _edit_drinks(db, event: dict, me: dict, change):
    """Die Getränke ändern, ohne Gleichzeitiges zu verlieren (Review #2634 S1): unter der Sperre der Liste neu lesen,
    ``change(drinks)`` ändert die Liste an Ort und Stelle (oder wirft ``TallyError``), geschrieben wird nur ``drinks`` -
    nie ``enabled``. Was Zeit braucht (Dolibarr, Bild prüfen), läuft vorher ohne Sperre."""
    try:
        async with _lock(db, event["id"]):
            doc = await tally_doc(db, event["id"]) or {}
            drinks = [dict(row) for row in doc.get("drinks") or []]
            result = await change(drinks)
            await _store(db, event, {"drinks": drinks}, me)
            return result
    except MutationLockBusy as exc:
        raise TallyError(409, BUSY_TEXT) from exc


def _same_name(drinks: list[dict], name: str, *, other_than: str | None = None) -> None:
    if any(row.get("id") != other_than and _normalized(row.get("name")) == _normalized(name) for row in drinks):
        raise TallyError(409, f"„{name}“ steht schon auf der Liste.")


def _find_drink(drinks: list[dict], drink_id: str) -> dict:
    drink = next((row for row in drinks if row.get("id") == drink_id), None)
    if not drink:
        raise TallyError(404, "Dieses Getränk gibt es auf der Liste nicht.")
    return drink


async def warehouses(db) -> dict:
    """Die Lager aus dem Dolibarr des Vereins zur Auswahl (#2655)."""
    return await event_tally_stock.warehouses(db)


async def set_warehouse(db, event: dict, me: dict, warehouse_id: int | None, *, can_manage: bool = True) -> dict:
    """Das Lager der Strichliste wählen oder abwählen (#2655) - danach wird der Bestand gleich gelesen."""
    try:
        await event_tally_stock.set_warehouse(db, event, me, warehouse_id)
    except event_tally_stock.StockError as exc:
        raise TallyError(exc.status, exc.detail) from exc
    return await admin_view(db, event, can_manage=can_manage)


async def refresh_stock(db, event: dict, *, can_manage: bool = True) -> dict:
    """„Bestand neu lesen“ (#2655): den Lagerstand jetzt aus Dolibarr holen."""
    await event_tally_stock.refresh(db, event["id"])
    return await admin_view(db, event, can_manage=can_manage)


async def resend_stock(db, event: dict, me: dict, *, can_manage: bool = True) -> dict:
    """„Erneut senden“ (#2655): fehlgeschlagene Lagerbuchungen noch einmal - genau einmal, vorher wird nachgesehen."""
    await event_tally_stock.resend(db, event, me)
    return await admin_view(db, event, can_manage=can_manage)


def _category_name(label) -> str:
    """Der Name einer Dolibarr-Kategorie für den Vergleich: Dolibarr liefert Namen oft als HTML („Getr&auml;nke“) -
    erst entschlüsseln, dann klein und ohne Akzente."""
    return _normalized(html.unescape(html.unescape(str(label or ""))))


def _drink_category(categories: list[dict]) -> dict | None:
    """Die Kategorie „Getränke“ - auf jeder Ebene (auch als Unterkategorie, etwa unter „Verkaufsstelle“)."""
    return next((row for row in categories or [] if _category_name(row.get("label")) in DRINK_CATEGORY_NAMES), None)


class _Categories(list):
    """Die Produkt-Kategorien als Liste - mit ``unreadable``, wenn Dolibarr sie nicht herausgegeben hat."""

    unreadable = ""


async def _categories(client) -> list[dict]:
    """Die Produkt-Kategorien - scheitert die Abfrage, egal wie (Modul aus, kein Recht, gestört), gibt es keine: dann
    gelten die Waren (Nachprüfung C). Warum, steht in ``unreadable`` (für den Hinweis in der Verwaltung)."""
    from services.dolibarr_client import DolibarrError

    try:
        return _Categories(await client.categories("product"))
    except DolibarrError as exc:
        logger.info("Strichliste: Produkt-Kategorien nicht lesbar (%s) - Auswahl aus den Waren", log_safe(exc.kind))
        found = _Categories()
        found.unreadable = str(exc.kind or "error")
        return found


def _goods_note(found: list[dict]) -> str:
    """Warum die Auswahl alle Waren zeigt statt der Kategorie „Getränke“ - damit die Verwaltung es beheben kann."""
    unreadable = getattr(found, "unreadable", "")
    if unreadable in ("forbidden", "unauthorized"):
        return ("Dolibarr gibt die Produkt-Kategorien nicht heraus – dem Website-Benutzer in Dolibarr fehlt das Recht "
                "„Kategorien lesen“.")
    if unreadable:
        return "Die Produkt-Kategorien aus Dolibarr ließen sich gerade nicht lesen."
    return f"In Dolibarr gibt es keine Produkt-Kategorie „Getränke“ ({len(found)} Produkt-Kategorien gelesen)."


async def _catalog(client) -> dict:
    """Kategorie „Getränke“ und Waren gleichzeitig holen: gibt es die Kategorie, gelten nur deren Artikel. Bricht eine
    Abfrage ab (Fehler, Zeitgrenze), wird die andere beendet - es läuft nichts im Hintergrund weiter."""
    tasks = [asyncio.create_task(_categories(client)), asyncio.create_task(client.products(mode=1, max_rows=PRODUCT_MAX))]
    try:
        # Der erste Fehler entscheidet sofort - nicht erst, wenn die langsamere Abfrage fertig ist.
        await asyncio.wait(tasks, return_when=asyncio.FIRST_EXCEPTION)
        for task in tasks:
            if task.done() and not task.cancelled() and task.exception() is not None:
                raise task.exception()
        found = tasks[0].result()
        goods, complete = tasks[1].result()
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
    category = _drink_category(found)
    if category:
        rows, complete = await client.products(category=int(category["id"]), max_rows=PRODUCT_MAX)
        label = html.unescape(html.unescape(str(category.get("label") or ""))).strip() or "Getränke"
        return {"rows": rows, "complete": complete, "source": "category", "category_label": label, "source_note": ""}
    return {"rows": goods, "complete": complete, "source": "goods", "category_label": "", "source_note": _goods_note(found)}


async def _checked_product(client, product_id: int) -> dict:
    """Ein Produkt für die Liste (Nachprüfung D): gibt es die Kategorie „Getränke“, nur ein Artikel daraus; sonst nur eine
    Ware - nie eine Leistung wie ein Mitgliedsbeitrag."""
    row = await client.product(int(product_id))
    category = _drink_category(await _categories(client))
    if category:
        rows, _complete = await client.products(category=int(category["id"]), max_rows=PRODUCT_MAX)
        if int(product_id) not in {int(item.get("id") or 0) for item in rows}:
            raise TallyError(400, "Dieses Produkt steht in Dolibarr nicht in der Kategorie „Getränke“.")
    elif str(row.get("fk_product_type", row.get("type", 0))) == "1":
        raise TallyError(400, "Das ist eine Leistung, kein Getränk – in Dolibarr eine Kategorie „Getränke“ anlegen und es dort hineinlegen.")
    return row


async def dolibarr_products(db) -> dict:
    """Die Getränke zur Auswahl aus Dolibarr - Name und Bruttopreis wie bei den Event-Preisen. Nur die Kategorie
    „Getränke“, sonst alle verkäuflichen Waren; nie der ganze Katalog an Leistungen."""
    from services.dolibarr_billing import service_view
    from services.dolibarr_client import DolibarrClient, DolibarrError, load_settings

    settings = await load_settings(db)
    if settings.get("mode") == "off":
        return {"available": False, "reason": "not_connected",
                "reason_text": "Dolibarr ist nicht eingerichtet – Getränke gehen dann nur als eigener Eintrag mit Name und Preis.",
                "products": []}
    try:
        catalog = await asyncio.wait_for(_catalog(DolibarrClient(settings)), timeout=PRODUCT_WAIT_SECONDS)
    except asyncio.TimeoutError:
        return {"available": False, "reason": "timeout",
                "reason_text": "Dolibarr antwortet gerade zu langsam. Später noch einmal laden oder das Getränk als eigenen Eintrag anlegen.",
                "products": []}
    except DolibarrError as exc:
        return {"available": False, "reason": exc.kind,
                "reason_text": f"Dolibarr ist gerade nicht erreichbar ({exc.text}). Getränke gehen dann nur als eigener Eintrag.",
                "products": []}
    seen: set[int] = set()
    products = []
    for row in catalog["rows"]:
        view = service_view(row)
        if not view or view["id"] in seen:
            continue
        seen.add(view["id"])
        products.append({"id": view["id"], "ref": view["ref"], "label": view["label"], "amount_cents": view["amount_cents"],
                         "tax_rate": view["tax_rate"], "kind": "service" if str(row.get("fk_product_type", row.get("type", 0))) == "1" else "product"})
    products.sort(key=lambda item: (_normalized(item["label"]), item["id"]))
    return {"available": True, "source": catalog["source"], "category_label": catalog["category_label"],
            "source_note": catalog["source_note"], "complete": catalog["complete"], "limit": PRODUCT_MAX, "products": products}


async def _dolibarr_product(db, product_id: int) -> dict:
    """Ein Produkt für die Liste: eine Ware, oder ein Artikel der Kategorie „Getränke“ - nie eine beliebige Leistung."""
    from services.dolibarr_billing import service_view
    from services.dolibarr_client import DolibarrClient, DolibarrError, load_settings

    settings = await load_settings(db)
    if settings.get("mode") == "off":
        raise TallyError(409, "Dolibarr ist nicht eingerichtet – bitte das Getränk als eigenen Eintrag anlegen.")
    try:
        # Unter derselben Zeitgrenze wie die Auswahl - auch das einzelne Produkt wartet nie länger.
        row = await asyncio.wait_for(_checked_product(DolibarrClient(settings), product_id), timeout=PRODUCT_WAIT_SECONDS)
    except asyncio.TimeoutError as exc:
        raise TallyError(504, "Dolibarr antwortet gerade zu langsam – bitte später noch einmal.") from exc
    except DolibarrError as exc:
        if exc.kind == "not_found":
            raise TallyError(404, "Dieses Produkt gibt es in Dolibarr nicht.") from exc
        raise TallyError(502, f"Dolibarr ist gerade nicht erreichbar ({exc.text}).") from exc
    view = service_view(row)
    if not view:
        raise TallyError(409, "Dieses Produkt ist in Dolibarr nicht verkaufbar.")
    if view["amount_cents"] > PRICE_MAX_CENTS:
        raise TallyError(400, "Preis: höchstens 100 € je Getränk.")
    return view


async def add_drink(db, event: dict, me: dict, raw: dict) -> dict:
    """Ein Getränk aufnehmen: aus Dolibarr (``product_id``) mit Momentaufnahme von Name und Preis, sonst von Hand."""
    from services import event_tally_images

    def allowed(drinks: list[dict], drink: dict) -> None:
        """Höchstzahl, Produkt und Name - vor dem Warten auf Dolibarr und noch einmal unter der Sperre."""
        if len(drinks) >= DRINK_LIMIT:
            raise TallyError(409, f"Höchstens {DRINK_LIMIT} Getränke je Event.")
        if drink.get("product_id") and any(row.get("product_id") == drink["product_id"] for row in drinks):
            raise TallyError(409, "Dieses Produkt steht schon auf der Liste.")
        if drink.get("name"):
            _same_name(drinks, drink["name"])

    current = list((await tally_doc(db, event["id"]) or {}).get("drinks") or [])
    notice = ""
    if raw.get("product_id") not in (None, ""):
        try:
            product_id = int(raw["product_id"])
        except (TypeError, ValueError) as exc:
            raise TallyError(400, "Ungültige Produktnummer.") from exc
        allowed(current, {"product_id": product_id})
        view = await _dolibarr_product(db, product_id)
        drink = {"name": view["label"][:NAME_MAX], "price_cents": view["amount_cents"], "source": SOURCE_DOLIBARR,
                 "product_id": view["id"], "product_ref": view["ref"], "tax_rate": view["tax_rate"]}
        allowed(current, drink)
        # Das Bild als Momentaufnahme wie der Preis (#2634) - scheitert es, kommt das Getränk ohne Bild, mit Hinweis.
        image = await event_tally_images.from_dolibarr(db, view, me)
        drink.update(image["fields"])
        notice = image["notice"]
    else:
        drink = {"name": _clean_text(raw.get("name"), low=NAME_MIN, high=NAME_MAX, what="Name"), "price_cents": _price(raw.get("price")),
                 "source": SOURCE_MANUAL, "product_id": None, "product_ref": "", "tax_rate": None,
                 **event_tally_images.empty_fields(), "image_issue": None}
        allowed(current, drink)
    now = now_utc().isoformat()
    drink.update({"id": new_id(), "active": True, "added_at": now, "added_by": me["id"], "price_taken_at": now})

    async def insert(drinks: list[dict]) -> None:
        allowed(drinks, drink)
        drinks.append(drink)

    try:
        await _edit_drinks(db, event, me, insert)
    except TallyError:
        # Inzwischen kam dasselbe Getränk oder das vierzigste dazu: das eben abgelegte Bild nicht verwaist liegen lassen.
        await event_tally_images.discard(db, drink)
        raise
    await _audit(db, "event.tally.drink_add", me["id"], event,
                 {"drink_id": drink["id"], "name": drink["name"], "cents": drink["price_cents"], "source": drink["source"],
                  "image_url": drink.get("image_url"), "image_issue": drink.get("image_issue")})
    if drink["source"] == SOURCE_DOLIBARR:
        # Mit Lager (#2655) gleich den Bestand des neuen Getränks lesen; ohne Lager passiert nichts.
        await event_tally_stock.refresh(db, event["id"])
    return {**await admin_view(db, event), "image_notice": notice, "drink_id": drink["id"]}


async def update_drink(db, event: dict, me: dict, drink_id: str, raw: dict) -> dict:
    """Aktiv/inaktiv, den Preis bewusst aus Dolibarr neu übernehmen (``refresh``) oder - bei eigenen Einträgen - Name
    und Preis ändern. Gesetzte Striche behalten immer ihren Preis."""
    from services import event_tally_images

    now = now_utc().isoformat()
    notice = ""
    # Was Dolibarr liefert, wird ohne Sperre geholt (es kann dauern) und erst unter der Sperre eingesetzt (Review S1).
    fetched: dict = {}
    old_url = None
    if raw.get("refresh"):
        current = [dict(row) for row in (await tally_doc(db, event["id"]) or {}).get("drinks") or []]
        drink = _find_drink(current, drink_id)
        old_url = drink.get("image_url")
        if drink.get("source") != SOURCE_DOLIBARR or not drink.get("product_id"):
            raise TallyError(409, "Nur Getränke aus Dolibarr lassen sich aus Dolibarr neu übernehmen.")
        view = await _dolibarr_product(db, drink["product_id"])
        fetched = {"name": view["label"][:NAME_MAX], "price_cents": view["amount_cents"], "product_ref": view["ref"],
                   "tax_rate": view["tax_rate"], "price_taken_at": now}
        # Der Name zuerst (Review K3): passt er nicht, wird kein Bild abgelegt, das dann verwaist liegen bliebe.
        _same_name(current, fetched["name"], other_than=drink_id)
        # Neu übernehmen ersetzt auch das Bild (#2634); ist Dolibarr nur kurz weg, bleibt das bisherige.
        image = await event_tally_images.from_dolibarr(db, view, me, current=drink)
        fetched.update(image["fields"])
        notice = image["notice"]
    seen: dict = {}

    async def apply(drinks: list[dict]) -> None:
        drink = _find_drink(drinks, drink_id)
        seen["before"] = {"name": drink.get("name"), "cents": drink.get("price_cents"), "active": drink.get("active", True),
                          "image_url": drink.get("image_url")}
        if "active" in raw and raw["active"] is not None:
            drink["active"] = bool(raw["active"])
        drink.update(fetched)
        if drink.get("source") == SOURCE_MANUAL:
            if raw.get("name") is not None:
                drink["name"] = _clean_text(raw.get("name"), low=NAME_MIN, high=NAME_MAX, what="Name")
            if raw.get("price") is not None:
                drink["price_cents"] = _price(raw.get("price"))
                drink["price_taken_at"] = now
        elif raw.get("name") is not None or raw.get("price") is not None:
            raise TallyError(409, "Name und Preis kommen bei diesem Getränk aus Dolibarr – „Aus Dolibarr neu übernehmen“ nutzen.")
        _same_name(drinks, drink["name"], other_than=drink_id)
        seen["after"] = {"name": drink.get("name"), "cents": drink.get("price_cents"), "active": drink.get("active", True),
                         "image_url": drink.get("image_url")}

    try:
        await _edit_drinks(db, event, me, apply)
    except TallyError:
        if fetched.get("image_url") and fetched["image_url"] != old_url:
            await event_tally_images.discard(db, fetched)
        raise
    if seen["after"] != seen["before"]:
        await _audit(db, "event.tally.drink_update", me["id"], event, {"drink_id": drink_id, "before": seen["before"], "after": seen["after"]})
    return {**await admin_view(db, event), "image_notice": notice}


async def set_drink_image(db, event: dict, me: dict, drink_id: str, file) -> dict:
    """Bild eines eigenen Eintrags hochladen (#2634) - dieselbe Prüfung wie aus Dolibarr. Ein Getränk aus Dolibarr bekommt
    sein Bild aus Dolibarr („Aus Dolibarr neu übernehmen“). ``file=None`` entfernt das Bild."""
    from services import event_tally_images

    def own_entry(drinks: list[dict]) -> dict:
        drink = _find_drink(drinks, drink_id)
        if drink.get("source") == SOURCE_DOLIBARR:
            raise TallyError(409, "Das Bild dieses Getränks kommt aus Dolibarr – dort unter „Verknüpfte Dateien“ hinterlegen und "
                                  "„Aus Dolibarr neu übernehmen“ tippen.")
        return drink

    own_entry([dict(row) for row in (await tally_doc(db, event["id"]) or {}).get("drinks") or []])
    if file is None:
        fields = {**event_tally_images.empty_fields(), "image_issue": None}
    else:
        # Prüfen und Ablegen ohne Sperre (Review S1) - eingesetzt wird unter der Sperre.
        try:
            fields = await event_tally_images.from_upload(db, file, me)
        except event_tally_images.ImageRefused as exc:
            raise TallyError(413 if exc.code == "too_large" else 400, event_tally_images.issue_text(exc.code)) from exc
    seen: dict = {}

    async def apply(drinks: list[dict]) -> None:
        drink = own_entry(drinks)
        seen["before"] = drink.get("image_url")
        drink.update(fields)

    try:
        await _edit_drinks(db, event, me, apply)
    except TallyError:
        if file is not None:
            await event_tally_images.discard(db, fields)
        raise
    if fields.get("image_url") != seen["before"]:
        await _audit(db, "event.tally.drink_update", me["id"], event,
                     {"drink_id": drink_id, "before": {"image_url": seen["before"]}, "after": {"image_url": fields.get("image_url")}})
    return await admin_view(db, event)


async def remove_drink(db, event: dict, me: dict, drink_id: str) -> dict:
    removed: dict = {}

    async def take_out(drinks: list[dict]) -> None:
        removed.update(_find_drink(drinks, drink_id))
        # Unter derselben Sperre wie die Striche: zwischen Prüfen und Entfernen kommt kein Strich mehr dazu.
        if await db.event_tally_marks.count_documents({"event_id": event["id"], "drink_id": drink_id}):
            raise TallyError(409, "Für dieses Getränk gibt es schon Striche – es lässt sich nur noch deaktivieren.")
        drinks[:] = [row for row in drinks if row.get("id") != drink_id]

    await _edit_drinks(db, event, me, take_out)
    drink = removed
    await _audit(db, "event.tally.drink_remove", me["id"], event, {"drink_id": drink_id, "name": drink.get("name")})
    return await admin_view(db, event)


async def close(db, event: dict, me: dict) -> dict:
    """Abschließen: unter derselben Sperre wie die Striche - danach kommt keiner mehr durch, Zurücknehmen auch nicht.
    Alle Terminal-Links des Events werden dabei widerrufen (Fabian, 30.11.) - jeder mit Protokoll."""
    try:
        async with _lock(db, event["id"]):
            doc = await tally_doc(db, event["id"])
            if not is_enabled(doc):
                raise TallyError(409, OFF_TEXT)
            if not is_closed(doc):
                await _store(db, event, {"closed_at": now_utc().isoformat(), "closed_by": me["id"]}, me)
                revoked = await _revoke_all_terminals(db, event, me)
                await _audit(db, "event.tally.close", me["id"], event, {"terminals_revoked": revoked})
    except MutationLockBusy as exc:
        raise TallyError(409, "Gerade wird getippt – bitte gleich noch einmal abschließen.") from exc
    return await admin_view(db, event)


async def _revoke_all_terminals(db, event: dict, me: dict) -> int:
    now = now_utc().isoformat()
    links = await list_terminals(db, event)
    for link in links:
        await db.access_links.update_one({"id": link["id"], "is_active": {"$ne": False}},
                                         {"$set": {"is_active": False, "revoked_at": now, "revoked_by": me["id"], "updated_at": now,
                                                   "revoke_reason": "tally_closed"}})
        await _audit(db, "event.tally.terminal_revoke", me["id"], event, {"access_link_id": link["id"], "reason": "abgeschlossen"})
    return len(links)


async def reopen(db, event: dict, me: dict) -> dict:
    """Versehentlich abgeschlossen: wieder öffnen, mit Protokoll. Terminal-Links kommen dabei nicht zurück - bei Bedarf
    legt die Verwaltung einen neuen an."""
    doc = await tally_doc(db, event["id"])
    if is_closed(doc):
        await _store(db, event, {"closed_at": None, "closed_by": None, "settled_at": None}, me)
        await _audit(db, "event.tally.reopen", me["id"], event, {})
    return await admin_view(db, event)


# ---------------------------------------------------------------- Terminals

def terminal_path(event_id: str, token: str) -> str:
    from urllib.parse import urlencode

    return f"/display/event/{event_id}/strichliste?{urlencode({'key': token})}"


def _terminal_view(link: dict) -> dict:
    return {"id": link["id"], "label": link.get("note") or "Terminal", "created_at": link.get("created_at"),
            "last_used_at": link.get("last_used_at")}


async def list_terminals(db, event: dict) -> list[dict]:
    rows = await db.access_links.find(
        {"target_type": "event", "target_id": event["id"], "grants": TERMINAL_GRANT, "is_active": {"$ne": False}},
        {"_id": 0, "token_hash": 0},
    ).sort([("created_at", 1)]).to_list(TERMINAL_LIMIT * 2)
    return [_terminal_view(row) for row in rows]


async def create_terminal(db, event: dict, me: dict, label: str | None) -> dict:
    """Ein Zugang für ein Terminal (Tablet im Vereinsheim): nur diese Strichliste dieses Events. Den Link gibt es nur in
    dieser Antwort - gespeichert wird der Hash. Anlegen geht jederzeit, Striche nur im Zeitfenster."""
    from services.access_links import hash_access_token, new_access_token

    if len(await list_terminals(db, event)) >= TERMINAL_LIMIT:
        raise TallyError(409, f"Höchstens {TERMINAL_LIMIT} Terminals je Event – ein altes zuerst widerrufen.")
    name = " ".join(str(label or "").split())[:TERMINAL_LABEL_MAX] or "Terminal"
    token = new_access_token()
    now = now_utc().isoformat()
    doc = {"id": new_id(), "target_type": "event", "target_id": event["id"], "grants": [TERMINAL_GRANT],
           "token_hash": hash_access_token(token), "expires_at": None, "max_uses": None, "use_count": 0, "user_id": None,
           "email": None, "note": name, "is_active": True, "created_by": me["id"], "created_at": now, "updated_at": now}
    await db.access_links.insert_one(dict(doc))
    await _audit(db, "event.tally.terminal_create", me["id"], event, {"access_link_id": doc["id"], "label": name})
    return {**_terminal_view(doc), "token": token, "path": terminal_path(event["id"], token)}


async def revoke_terminal_link(db, event: dict, me: dict, link_id: str) -> dict:
    existing = await db.access_links.find_one({"id": link_id, "target_id": event["id"], "grants": TERMINAL_GRANT}, {"_id": 0, "id": 1})
    if not existing:
        raise TallyError(404, "Dieses Terminal gibt es nicht.")
    now = now_utc().isoformat()
    await db.access_links.update_one({"id": link_id}, {"$set": {"is_active": False, "revoked_at": now, "revoked_by": me["id"], "updated_at": now}})
    await _audit(db, "event.tally.terminal_revoke", me["id"], event, {"access_link_id": link_id})
    return {"ok": True, "terminals": await list_terminals(db, event)}


# ---------------------------------------------------------------- Ausfuhr

CSV_PEOPLE = ("Name", "Art", "Angemeldet", "Striche", "Summe €", "Bezahlt €", "Offen €", "Guthaben €", "Stand", "Abgehakt am", "Abgehakt von",
              "Vom letzten Mal €", "Auf Rechnung €", "Auf nächste Liste €")
CSV_MARKS = ("Name", "Getränk", "Preis €", "Gesetzt am", "Weg", "Gerät", "Zurückgenommen am", "Grund")
CSV_PAYMENTS = ("Name", "Betrag €", "Bezahlt am", "Abgehakt von", "Storniert am", "Storniert von", "Grund", "Art")
CSV_VIEWS = ("people", "marks", "payments")


def _euro(cents) -> str:
    """Für die Tabellenkalkulation: „3,50“ ohne Zeichen - rechnet als Zahl."""
    value = int(cents or 0)
    euros, rest = divmod(abs(value), 100)
    return f"{'-' if value < 0 else ''}{euros},{rest:02d}"


def _csv_moment(value) -> str:
    """Amtlich „31.12.2026 23:45“ in Wiener Zeit (#1307) - sortierbar, mit Jahr."""
    from services.date_text import format_official_moment

    return format_official_moment(value) if value else ""


def _csv_name(row: dict) -> str:
    return f"{row['name']} ({row['tag']})" if row.get("tag") else row["name"]


async def export_csv(db, event: dict, me: dict, *, view: str = "people") -> str:
    """Die Strichliste als CSV: je Person Summe und Stand (``people``), jeder Strich mit Protokoll (``marks``) oder jede
    Zahlung samt Storno (``payments``, Teil 3).
    Keine Mail-Adresse, keine Konto-Kennung; eine Zelle wird nie zur Formel. Jeder Abruf steht im Protokoll."""
    if view not in CSV_VIEWS:
        raise TallyError(400, "Unbekannte Ansicht.")
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    if view == "people":
        data = await _admin_data(db, event)
        writer.writerow(CSV_PEOPLE)
        for row in data["guests"]:
            writer.writerow([safe_cell(value) for value in (
                _csv_name(row), row["kind_label"], "ja" if row["registered"] else "nein", row["count"], _euro(row["total_cents"]),
                _euro(row["cash_cents"]), _euro(row["balance_cents"]), _euro(row["overpaid_cents"]), row["pay_label"], _csv_moment(row.get("paid_at")),
                row.get("paid_by_name") or "",
            )] + [_euro(row["carry_cents"]), _euro(row["invoiced_cents"]), _euro(-row["moved_cents"])])
        count = len(data["guests"])
    elif view == "payments":
        data = await _admin_data(db, event)
        names = {row["key"]: _csv_name(row) for row in data["guests"]}
        payments = await _payments(db, event["id"])
        rows = []
        for key, payment in payments.items():
            # Geschwärzt bleibt geschwärzt - dann gilt der überschriebene Name an der Zahlung.
            name = payment.get("guest_name") if payment.get("anonymized_at") else names.get(key) or payment.get("guest_name")
            rows += [(name or "Teilnehmer", entry) for entry in payment_entries(payment)]
        rows.sort(key=lambda row: str(row[1].get("paid_at") or ""))
        people = await _names(db, [entry.get("paid_by") for _name, entry in rows] + [entry.get("revoked_by") for _name, entry in rows])
        writer.writerow(CSV_PAYMENTS)
        for name, entry in rows:
            # Der Betrag ist unsere eigene Zahl: eine Auszahlung („-8,00“) bleibt eine Zahl und wird nicht zu Text.
            writer.writerow([safe_cell(name), _euro(entry.get("cents"))] + [safe_cell(value) for value in (
                _csv_moment(entry.get("paid_at")), _payer(entry, people),
                _csv_moment(entry.get("revoked_at")), people.get(entry.get("revoked_by") or "", ""), entry.get("revoke_reason") or "",
                account.KIND_LABELS.get(entry.get("kind")) or "bar",
            )])
        count = len(rows)
    else:
        rows = await _marks(db, event["id"], active_only=False)
        writer.writerow(CSV_MARKS)
        for row in rows:
            writer.writerow([safe_cell(value) for value in (
                row.get("guest_name") or "Teilnehmer", row.get("drink_name") or "", _euro(row.get("price_cents")),
                _csv_moment(row.get("created_at")), VIA_LABELS.get(row.get("created_via"), ""), row.get("device_label") or "",
                _csv_moment(row.get("revoked_at")), row.get("revoke_reason") or row.get("note") or "",
            )])
        count = len(rows)
    await _audit(db, "event.tally.export", me["id"], event, {"view": view, "count": count})
    return buffer.getvalue()


# ---------------------------------------------------------------- Event löschen, Konto löschen, Auskunft

async def delete_block_reason(db, event: dict) -> str | None:
    """Mit Strichen - auch zurückgenommenen - oder einem abgehakten „bezahlt“ lässt sich ein Event nicht löschen: das wäre
    Geld ohne Nachweis. Absagen geht."""
    if await db.event_tally_marks.count_documents({"event_id": event["id"]}) or \
            await db.event_tally_payments.count_documents({"event_id": event["id"]}):
        return "Die Getränke-Strichliste hat Striche oder Zahlungen – so ein Event lässt sich nicht löschen, nur absagen."
    return None


async def forget_event(db, event_id: str) -> None:
    await db.event_tally_marks.delete_many({"event_id": event_id})
    await db.event_tally_payments.delete_many({"event_id": event_id})
    await event_tally_stock.forget_event(db, event_id)
    await db.event_tallies.delete_many({"event_id": event_id})


async def scrub_person(db, user_id: str, now: str) -> None:
    """Kontolöschung: Striche und Zahlungsstand bleiben als Zählung für die Kasse, der Name wird überschrieben."""
    for collection in (db.event_tally_marks, db.event_tally_payments):
        await collection.update_many({"user_id": user_id}, {"$set": {"guest_name": GONE, "anonymized_at": now}})
    await scrub_companions_of(db, [row["id"] async for row in db.event_registrations.find({"user_id": user_id}, {"_id": 0, "id": 1})], now)


async def scrub_companions_of(db, registration_ids: list[str], now: str) -> int:
    """Begleitungen dieser Anmeldungen ohne Namen an Strichen und „bezahlt“ - wie in der Anmeldung (#2615)."""
    from services.event_companions import ANONYMOUS_NAME

    if not registration_ids:
        return 0
    changed = 0
    for collection in (db.event_tally_marks, db.event_tally_payments):
        result = await collection.update_many(
            {"guest_kind": GUEST_COMPANION, "registration_id": {"$in": list(registration_ids)}, "anonymized_at": None},
            {"$set": {"guest_name": ANONYMOUS_NAME, "anonymized_at": now}})
        changed += int(getattr(result, "modified_count", 0) or 0)
    return changed


EXPORT_MARK_FIELDS = ("event_id", "guest_key", "drink_name", "price_cents", "created_at", "created_via", "revoked_at",
                      "revoked_via", "revoke_reason", "note")


def export_mark(row: dict) -> dict:
    """Auskunft: der eigene Strich - ohne Kennungen anderer (Verwaltung, Terminal)."""
    return {key: row.get(key) for key in EXPORT_MARK_FIELDS}


EXPORT_PAYMENT_FIELDS = ("event_id", "guest_key", "paid_cents", "paid_at", "updated_at")


def export_payment(row: dict) -> dict:
    """Auskunft: Summe und jede eigene Zahlung (Betrag, Zeit, Storno) - ohne Kennungen der Kasse."""
    return {**{key: row.get(key) for key in EXPORT_PAYMENT_FIELDS}, "paid_cents": paid_sum(row),
            "payments": [{"cents": int(entry.get("cents") or 0), "paid_at": entry.get("paid_at"), "revoked_at": entry.get("revoked_at"),
                          "kind": entry.get("kind") or "cash"} for entry in payment_entries(row)]}
