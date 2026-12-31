"""Shop-Einstellungen (#1706): Sichtbarkeitsstufe, Freigabe „Steuer geklärt“, Notschalter für Printful, Preise und der
Printful-Zugang. Ein Dokument ``settings`` mit ``id = "shop"``; geschrieben wird nur hier.

Stufen statt „Aus/Vorschau/Live“ (Entscheidung des Obmanns vom 27.10.2026, Kommentar in #1706):

- ``off`` Aus - niemand sieht den Shop (Vorgabe).
- ``admins`` Nur Admins (Test) - Finanzen und Superadmin, zum Testen.
- ``members`` Vereinsmitglieder - aktive Mitgliedschaft.
- ``public`` Öffentlich - alle. Einschalten nur Superadmin und nur mit der Freigabe „Steuer geklärt“ (#1701).

Wer den Shop sehen darf, entscheidet ``services/shop_access.py``. Der Notschalter „Bestellungen an Printful senden“
(Vorgabe aus) hängt nicht an der Stufe: jeder Aufruf bei Printful, der Geld kostet (Bestätigen), fragt vorher
``require_printful_writes``. Entwürfe kosten nichts und fragen ``require_printful_drafts`` (Stufe ab „Nur Admins“ und
Schlüssel) - so der Adapter aus #1705 (``services/printful_client.py``).

Sicher bei Unsinn in der Datenbank: eine unbekannte Stufe gilt als „Aus“, „Öffentlich“ ohne Freigabe ebenso, der
Notschalter ist nur bei genau ``True`` an, ungültige Beträge fallen auf die Vorgabe. Der Printful-Schlüssel liegt mit
``SETTINGS_ENCRYPTION_KEY`` verschlüsselt (``secret_store``) und verlässt dieses Modul nur über ``printful_api_key``.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from models import now_utc
from services import dolibarr_policy, shop_common, shop_operations
from services.pricing import TAX_PROFILES
from services.secret_store import decrypt_secret, encrypt_secret, secret_is_configured
from services.shop_common import ShopConflict, ShopError

SETTINGS_ID = "shop"
STAGES = ("off", "admins", "members", "public")
STAGE_LABELS = {"off": "Aus", "admins": "Nur Admins (Test)", "members": "Vereinsmitglieder", "public": "Öffentlich"}
STAGE_HINTS = {
    "off": "Niemand sieht den Shop.",
    "admins": "Nur Finanzen und Superadmin – zum Testen und für Entwürfe.",
    "members": "Angemeldete Mitglieder mit aktiver Mitgliedschaft.",
    "public": "Alle Besucherinnen und Besucher.",
}
# Zum Start nur Österreich; die EU-Öffnung folgt erst nach der steuerlichen Klärung (#1699, #1701).
# Stufen, in denen außer der Leitung jemand bestellen kann - ab hier braucht es die Shop-Angaben im Datenschutz (#1702).
ORDER_STAGES = ("members", "public")
SHIPPING_COUNTRIES = ("AT",)
# Mitglieder zahlen, was der Verein an Printful zahlt (#2135: brutto aus Ware, Versand und Steuer) - ohne Aufschlag.
MEMBER_MARKUP_CENTS = 0
MAX_PUBLIC_MARKUP_CENTS = 10_000
MAX_FALLBACK_SHIPPING_CENTS = 10_000
# Kein Artikel unter diesem Verkaufspreis (#1707): 0 € oder ein Tippfehler im Cent-Bereich wird nie veröffentlicht.
DEFAULT_MIN_PRICE_CENTS = 100
MAX_MIN_PRICE_CENTS = 10_000
MIN_KEY_LENGTH = 20
MAX_KEY_LENGTH = 300
UNREADABLE_KEY = "gespeichert, aber nicht lesbar – SETTINGS_ENCRYPTION_KEY in der .env prüfen"
NO_TAX_CLEARANCE = "Erst wenn die Steuer geklärt ist (#1701) – die Freigabe setzt der Superadmin."
ONLY_SUPERADMIN = "„Öffentlich“ schaltet nur der Superadmin ein."
# Preisänderung vor dem Auslösen (#2135): schätzt Printful nach dem Zahlungseingang um mehr als diesen Betrag teurer, geht
# die Bestellung nicht automatisch hinaus, sondern an die Leitung („Preis geändert“). Vorgabe 0,50 €.
DEFAULT_PRICE_TOLERANCE_CENTS = 50
MAX_PRICE_TOLERANCE_CENTS = 10_000
# Warenkorb (#1713): höchste Menge je Position und nach wie vielen Tagen ohne Änderung er verfällt.
MAX_CART_QUANTITY = 20
DEFAULT_CART_MAX_QUANTITY = 20
DEFAULT_CART_EXPIRY_DAYS = 30
MAX_CART_EXPIRY_DAYS = 365
# Zahlungserinnerungen (#1722, #1706 „Zahlungsbedingungen“): nach wie vielen Tagen ab Rechnung erinnert wird. Vorgabe
# 10 und 17 (Entscheidung Obmann 07.12.2026), leer heißt „keine Erinnerung“. Jede Bestellung friert die Tage beim
# Bestellen ein - eine Änderung wirkt nur auf neue Bestellungen.
DEFAULT_REMINDER_DAYS = (10, 17)
MAX_REMINDERS = 3
MAX_REMINDER_DAY = 60
# Steuerregeln (#1701): was die Vereinsbuchhaltung schriftlich entschieden hat, als Einstellung - nie ein Satz oder
# Betrag im Code. Steuerprofil für Versand und Zusatzkosten (``pricing.TAX_PROFILES``, leer = offen), Pflichttext auf
# jeder Shop-Rechnung (leer = keiner) und die jährliche Umsatzgrenze, ab der die Seite warnt (leer = keine Warnung).
# Jede Bestellung friert Profil und Text beim Bestellen ein - eine Änderung wirkt nur auf neue Bestellungen.
MAX_TAX_NOTE_LENGTH = 300
MAX_REVENUE_LIMIT_CENTS = 100_000_000  # eine Million Euro
REVENUE_WARN_PERCENT = 90
# Bestellungen, die nicht zum Umsatz zählen: nie zustande gekommen, storniert oder zurückgegeben. „Fehler“ (``failed``)
# zählt mit: ein Haltestand, aus dem bezahlte und schon versendete Bestellungen weitergehen (#1701).
REVENUE_EXCLUDED = ("cancelled", "expired", "returned")
# Steuerlich relevant (#1701): eine Änderung daran braucht immer einen Grund im Protokoll.
TAX_FIELDS = ("shipping_tax_profile", "invoice_tax_note", "revenue_limit_cents")
NO_SHIPPING_TAX = ("Erst das Steuerprofil für Versand und Zusatzkosten setzen (Ergebnis der steuerlichen Klärung, "
                   "#1701).")
NO_RATES_CONFIRMED = "Erst unter Finanzen → Rechnungsangaben „Steuersätze geprüft“ bestätigen (#322, #1701)."
UPDATE_FIELDS = ("stage", "orders_to_printful", "public_markup_cents", "fallback_shipping_cents", "min_price_cents",
                 "price_tolerance_cents", "cart_max_quantity", "cart_expiry_days", "payment_reminder_days",
                 "shipping_tax_profile", "invoice_tax_note", "revenue_limit_cents")


class ShopForbidden(ShopError):
    """Die Person darf diese Einstellung nicht ändern (Antwort 403)."""


class PrintfulWritesBlocked(ShopError):
    """Der Notschalter „Bestellungen an Printful senden“ ist aus - nichts, was Geld kostet, geht zu Printful."""


class PrintfulDraftsBlocked(ShopError):
    """Entwürfe an Printful sind gesperrt: Shop steht auf „Aus“ oder kein lesbarer Schlüssel."""


def _cents(value: Any, *, maximum: int, minimum: int = 0) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        return None
    return value


def _tolerance(value: Any) -> int:
    """Toleranz in Cent - 0 ist erlaubt (jede Verteuerung geht an die Leitung), Unsinn fällt auf die Vorgabe."""
    usable = _cents(value, maximum=MAX_PRICE_TOLERANCE_CENTS)
    return DEFAULT_PRICE_TOLERANCE_CENTS if usable is None else usable


def reminder_days(value: Any) -> list[int] | None:
    """Erinnerungstage: höchstens ``MAX_REMINDERS`` verschiedene ganze Tage von 1 bis ``MAX_REMINDER_DAY``, aufsteigend.
    ``None`` bei Unsinn."""
    if not isinstance(value, (list, tuple)) or len(value) > MAX_REMINDERS:
        return None
    if any(isinstance(day, bool) or not isinstance(day, int) or not 1 <= day <= MAX_REMINDER_DAY for day in value):
        return None
    if len(set(value)) != len(value):
        return None
    return sorted(value)


def _tax_profile(value: Any) -> str | None:
    return value if isinstance(value, str) and value in TAX_PROFILES else None


def clean_tax_note(value: Any) -> str | None:
    """Pflichttext der Shop-Rechnung: eine Zeile Text, höchstens ``MAX_TAX_NOTE_LENGTH`` Zeichen. ``None`` bei Unsinn."""
    if value is None:
        return ""
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    return text if len(text) <= MAX_TAX_NOTE_LENGTH else None


def _tax_cleared(value: Any) -> dict | None:
    if not isinstance(value, dict) or not value.get("at"):
        return None
    return {"at": str(value["at"]), "by": value.get("by"), "reason": value.get("reason")}


def normalized(raw: dict | None) -> dict:
    """Die gespeicherten Einstellungen mit sicheren Vorgaben - Unsinn wird zu „aus“, nie zu „an“."""
    raw = raw or {}
    stage = raw.get("stage") if raw.get("stage") in STAGES else "off"
    return {
        "stage": stage,
        "orders_to_printful": raw.get("orders_to_printful") is True,
        "public_markup_cents": _cents(raw.get("public_markup_cents"), maximum=MAX_PUBLIC_MARKUP_CENTS) or 0,
        "fallback_shipping_cents": _cents(raw.get("fallback_shipping_cents"), minimum=1,
                                          maximum=MAX_FALLBACK_SHIPPING_CENTS),
        "min_price_cents": _cents(raw.get("min_price_cents"), minimum=1, maximum=MAX_MIN_PRICE_CENTS)
        or DEFAULT_MIN_PRICE_CENTS,
        "price_tolerance_cents": _tolerance(raw.get("price_tolerance_cents")),
        "cart_max_quantity": _cents(raw.get("cart_max_quantity"), minimum=1, maximum=MAX_CART_QUANTITY)
        or DEFAULT_CART_MAX_QUANTITY,
        "cart_expiry_days": _cents(raw.get("cart_expiry_days"), minimum=1, maximum=MAX_CART_EXPIRY_DAYS)
        or DEFAULT_CART_EXPIRY_DAYS,
        "payment_reminder_days": list(DEFAULT_REMINDER_DAYS) if reminder_days(raw.get("payment_reminder_days")) is None
        else reminder_days(raw.get("payment_reminder_days")),
        "tax_cleared": _tax_cleared(raw.get("tax_cleared")),
        "shipping_tax_profile": _tax_profile(raw.get("shipping_tax_profile")),
        "invoice_tax_note": clean_tax_note(raw.get("invoice_tax_note")) or "",
        "revenue_limit_cents": _cents(raw.get("revenue_limit_cents"), minimum=1, maximum=MAX_REVENUE_LIMIT_CENTS),
        # Vorab-Prüfung (#1719): vom Superadmin abgeschaltete Regeln mit Grund - sonst gilt jede Regel.
        "precheck_off": {str(key): value for key, value in (raw.get("precheck_off") or {}).items()
                         if isinstance(value, dict)} if isinstance(raw.get("precheck_off"), dict) else {},
        "printful_api_key": raw.get("printful_api_key") or "",
        "printful_key_saved_at": raw.get("printful_key_saved_at"),
        "printful_key_saved_by": raw.get("printful_key_saved_by"),
        "printful_last_test": raw.get("printful_last_test") if isinstance(raw.get("printful_last_test"), dict) else None,
        # Webhooks (#1720): das Geheimnis aus der Webhook-Einrichtung bei Printful, verschlüsselt wie der Schlüssel.
        "printful_webhook_secret": raw.get("printful_webhook_secret") or "",
        "printful_webhook_saved_at": raw.get("printful_webhook_saved_at"),
        "updated_at": raw.get("updated_at"),
        "updated_by": raw.get("updated_by"),
    }


async def load(db) -> dict:
    return normalized(await db.settings.find_one({"id": SETTINGS_ID}, {"_id": 0}))


def effective_stage(config: dict) -> str:
    """Die Stufe, die wirklich gilt: „Öffentlich“ ohne Freigabe „Steuer geklärt“ (etwa von Hand in der Datenbank) gilt
    als „Aus“ - nie als offener Shop."""
    stage = config.get("stage") if config.get("stage") in STAGES else "off"
    if stage == "public" and not config.get("tax_cleared"):
        return "off"
    return stage


def key_state(config: dict) -> str:
    """„missing“, „ok“ oder „unreadable“ - ohne den Schlüssel herauszugeben."""
    stored = config.get("printful_api_key")
    if not secret_is_configured(stored):
        return "missing"
    try:
        decrypt_secret(stored)
    except RuntimeError:
        return "unreadable"
    return "ok"


async def printful_api_key(db) -> str | None:
    """Der entschlüsselte Schlüssel - nur für den Aufruf bei Printful, nie für eine Antwort oder ein Log."""
    config = await load(db)
    if key_state(config) != "ok":
        return None
    return decrypt_secret(config["printful_api_key"])


# ---------------------------------------------------------------- Preise und Versand

def markup_cents(config: dict, buyer_kind: str, product: dict) -> int:
    """Aufschlag je Artikel: Mitglieder zahlen den Selbstkostenpreis (0). Öffentlich gilt der eigene Aufschlag des
    Produkts, **falls gesetzt** - er ersetzt den allgemeinen Aufschlag des Shops (Entscheidung zu #1707), auch wenn er
    0 ist. Nicht gesetzt (``None``) heißt: der allgemeine gilt."""
    if buyer_kind != "public":
        return MEMBER_MARKUP_CENTS
    own = product.get("markup_cents")
    if isinstance(own, int) and not isinstance(own, bool):
        return own
    return int(config.get("public_markup_cents") or 0)


def check_min_price(config: dict, cents: int | None, label: str = "Preis") -> None:
    """Verkaufspreise unter dem Mindestpreis (Vorgabe 1 €) gibt es nicht - auch nicht 0 €."""
    if cents is not None and cents < config["min_price_cents"]:
        minimum = config["min_price_cents"]
        raise ShopError(f"{label} unter dem Mindestpreis ({minimum // 100},{minimum % 100:02d} €).")


def check_shipping_country(country: str) -> None:
    if country not in SHIPPING_COUNTRIES:
        raise ShopError("Lieferung derzeit nur nach Österreich (AT).")


def shipping_cents(config: dict, estimate: Any) -> int:
    """Versand: die Schätzung von Printful, sonst die Ersatzpauschale. Fehlt beides, wird nicht bestellt - lieber eine
    klare Absage als ein Versand zum Nulltarif."""
    usable = _cents(estimate, maximum=MAX_FALLBACK_SHIPPING_CENTS)
    if usable is not None:
        return usable
    if config.get("fallback_shipping_cents"):
        return int(config["fallback_shipping_cents"])
    raise ShopError("Versand lässt sich gerade nicht berechnen. Bitte später noch einmal versuchen.")


# ---------------------------------------------------------------- Notschalter

async def printful_writes_allowed(db) -> bool:
    """Nur mit Schalter an **und** lesbarem Schlüssel - steht der Schalter (etwa nach einem Rennen mit „Schlüssel
    entfernen“) ohne Schlüssel an, bleibt alles zu."""
    config = await load(db)
    return config["orders_to_printful"] and key_state(config) == "ok"


async def require_printful_writes(db) -> None:
    """Pflicht vor jedem Aufruf bei Printful, der Geld kostet (Bestätigung, Storno einer bestätigten Bestellung): ist
    der Notschalter aus oder fehlt ein lesbarer Schlüssel, geht nichts hinaus - unabhängig von der Stufe."""
    if not await printful_writes_allowed(db):
        raise PrintfulWritesBlocked("Bestellungen an Printful senden ist ausgeschaltet.")
    # Nach einer Wiederherstellung (#1730) erst der Abgleich - sonst ginge eine schon bestätigte Bestellung zweimal raus.
    if await shop_operations.restore_pending(db):
        raise PrintfulWritesBlocked(shop_operations.RESTORE_BLOCKED)


# Entwürfe (#1705, #2062): ein Entwurf bei Printful wird nie produziert und nie bezahlt. Darum gehen Entwurf anlegen,
# Entwurf löschen und Druckdateien hinterlegen auch bei ausgeschaltetem Notschalter - aber nur, wenn der Shop
# mindestens in der Stufe „Nur Admins (Test)“ steht und ein lesbarer Schlüssel da ist.
DRAFT_STAGES = ("admins", "members", "public")


async def printful_drafts_allowed(db) -> bool:
    config = await load(db)
    return effective_stage(config) in DRAFT_STAGES and key_state(config) == "ok"


async def require_printful_drafts(db) -> None:
    """Pflicht vor jedem Entwurfs-Aufruf bei Printful. Der Notschalter spielt hier keine Rolle (siehe oben)."""
    if not await printful_drafts_allowed(db):
        raise PrintfulDraftsBlocked("Entwürfe an Printful erst ab der Stufe „Nur Admins (Test)“ und mit "
                                    "hinterlegtem Schlüssel.")


class PrintfulKeyMissing(PrintfulDraftsBlocked):
    """Kein lesbarer Printful-Schlüssel - auch Aufräumen bei Printful geht dann nicht."""


async def require_printful_key(db) -> None:
    """Nur fürs **Aufräumen von Testentwürfen** (#2062): einen offenen Testentwurf löschen geht auch, wenn der Shop
    wieder auf „Aus“ steht - sonst bliebe er bei Printful liegen. Dafür reicht ein lesbarer Schlüssel. Alles, was einen
    Entwurf anlegt, und jede echte Bestellung bleiben bei ``require_printful_drafts`` bzw.
    ``require_printful_writes``."""
    if key_state(await load(db)) != "ok":
        raise PrintfulKeyMissing("Kein lesbarer Printful-Schlüssel hinterlegt.")


# ---------------------------------------------------------------- Schreiben (immer mit Grund und Protokoll)

KEY_PRESENT = {"printful_api_key": {"$exists": True, "$nin": ["", None]}}
NO_KEY = "Erst den Printful-Schlüssel hinterlegen – ohne Schlüssel kann nichts gesendet werden."


async def _save(db, fields: dict, *, actor_id: str, only_if: dict | None = None) -> bool:
    """Ein einziges Update. Mit ``only_if`` bedingt und ohne Anlegen: ``False``, wenn die Bedingung nicht mehr gilt."""
    now = now_utc().isoformat()
    result = await db.settings.update_one({"id": SETTINGS_ID, **(only_if or {})},
                                          {"$set": {"id": SETTINGS_ID, **fields, "updated_at": now,
                                                    "updated_by": actor_id}},
                                          upsert=only_if is None)
    return only_if is None or result.matched_count == 1


async def update(db, changes: dict, *, actor: dict, is_superadmin: bool, reason: Any) -> tuple[dict, list[str]]:
    """Stufe, Notschalter, Aufschlag und Ersatzpauschale ändern. Liefert (Einstellungen, geänderte Felder)."""
    unknown = sorted(set(changes) - set(UPDATE_FIELDS))
    if unknown:
        raise ShopError(f"Unbekannte Einstellungen ({', '.join(unknown)}).")
    current = await load(db)
    after: dict = {}
    for field, value in changes.items():
        if field == "stage" and value not in STAGES:
            raise ShopError("Unbekannte Stufe.")
        if field == "orders_to_printful" and not isinstance(value, bool):
            raise ShopError("Der Notschalter ist an oder aus.")
        if field == "public_markup_cents" and _cents(value, maximum=MAX_PUBLIC_MARKUP_CENTS) is None:
            raise ShopError("Aufschlag: ganze Cent, 0 bis 100 €.")
        if field == "fallback_shipping_cents" and value is not None and _cents(
                value, minimum=1, maximum=MAX_FALLBACK_SHIPPING_CENTS) is None:
            raise ShopError("Ersatzpauschale: ganze Cent, 0,01 bis 100 € - oder leer für keine.")
        if field == "min_price_cents" and _cents(value, minimum=1, maximum=MAX_MIN_PRICE_CENTS) is None:
            raise ShopError("Mindestpreis: ganze Cent, 0,01 bis 100 €.")
        if field == "price_tolerance_cents" and _cents(value, maximum=MAX_PRICE_TOLERANCE_CENTS) is None:
            raise ShopError("Toleranz bei Preisänderung: ganze Cent, 0 bis 100 €.")
        if field == "cart_max_quantity" and _cents(value, minimum=1, maximum=MAX_CART_QUANTITY) is None:
            raise ShopError(f"Höchste Menge je Position: 1 bis {MAX_CART_QUANTITY}.")
        if field == "cart_expiry_days" and _cents(value, minimum=1, maximum=MAX_CART_EXPIRY_DAYS) is None:
            raise ShopError(f"Warenkorb verfällt nach 1 bis {MAX_CART_EXPIRY_DAYS} Tagen.")
        if field == "payment_reminder_days":
            value = reminder_days(value)
            if value is None:
                raise ShopError(f"Erinnerungen: bis zu {MAX_REMINDERS} verschiedene Tage von 1 bis {MAX_REMINDER_DAY} "
                                "- oder keine.")
        if field == "shipping_tax_profile" and value is not None and _tax_profile(value) is None:
            raise ShopError("Unbekanntes Steuerprofil.")
        if field == "invoice_tax_note":
            value = clean_tax_note(value)
            if value is None:
                raise ShopError(f"Pflichttext: höchstens {MAX_TAX_NOTE_LENGTH} Zeichen.")
        if field == "revenue_limit_cents" and value is not None and _cents(
                value, minimum=1, maximum=MAX_REVENUE_LIMIT_CENTS) is None:
            raise ShopError("Umsatzgrenze: ganze Cent, 0,01 € bis 1 Million € - oder leer für keine Warnung.")
        if current[field] != value:
            after[field] = value
    if not after:
        return current, []
    if current["tax_cleared"] and "shipping_tax_profile" in after and after["shipping_tax_profile"] is None:
        raise ShopConflict("Das Steuerprofil bleibt gesetzt, solange die Steuer als geklärt freigegeben ist.")
    if after.get("stage") == "public":
        if not is_superadmin:
            raise ShopForbidden(ONLY_SUPERADMIN)
        if not current["tax_cleared"]:
            raise ShopConflict("„Öffentlich“ ist gesperrt, bis die Steuer geklärt ist (#1701).")
    switching_on = after.get("orders_to_printful") is True
    # Kritisch und deshalb mit Pflicht-Grund: „Öffentlich“, Notschalter einschalten und die Steuerregeln.
    shop_common.clean_reason(reason, required=after.get("stage") == "public" or switching_on
                             or any(field in after for field in TAX_FIELDS))
    if switching_on and key_state(current) != "ok":
        raise ShopConflict(NO_KEY)
    # Einschalten nur, solange der Schlüssel noch da ist - als ein bedingtes Update, damit ein gleichzeitiges
    # „Schlüssel entfernen“ nie mit Schalter an ohne Schlüssel endet. Erst schreiben, dann protokollieren.
    if not await _save(db, after, actor_id=actor["id"], only_if=KEY_PRESENT if switching_on else None):
        raise ShopConflict(NO_KEY)
    await shop_common.record_admin_action(
        db, "shop.config", actor_id=actor["id"], target_id=SETTINGS_ID, reason=reason,
        data={"before": {field: current[field] for field in after}, "after": after})
    return await load(db), sorted(after)


async def set_tax_clearance(db, cleared: bool, *, actor: dict, reason: Any, rates_confirmed: bool = False) -> dict:
    """Freigabe „Steuer geklärt“ (#1701) - nur Superadmin (prüft die Route), Pflicht-Grund. Freigeben nur mit gesetztem
    Steuerprofil für Versand und mit „Steuersätze geprüft“ (``rates_confirmed``, Rechnungsangaben, #322). Zurücknehmen
    geht nur, wenn der Shop nicht öffentlich ist."""
    text = shop_common.clean_reason(reason, required=True)
    current = await load(db)
    if bool(current["tax_cleared"]) == cleared:
        return current
    if cleared and not current["shipping_tax_profile"]:
        raise ShopConflict(NO_SHIPPING_TAX)
    if cleared and not rates_confirmed:
        raise ShopConflict(NO_RATES_CONFIRMED)
    if not cleared and current["stage"] == "public":
        raise ShopConflict("Erst die Stufe unter „Öffentlich“ setzen, dann die Freigabe zurücknehmen.")
    value = {"at": now_utc().isoformat(), "by": actor["id"], "reason": text} if cleared else None
    await shop_common.record_admin_action(db, "shop.config", actor_id=actor["id"], target_id=SETTINGS_ID,
                                          reason=reason, data={"before": {"tax_cleared": not cleared},
                                                               "after": {"tax_cleared": cleared}})
    await _save(db, {"tax_cleared": value}, actor_id=actor["id"])
    return await load(db)


WEBHOOK_SECRET_LENGTHS = (32, 128)  # Hex-Zeichen


def webhook_state(config: dict) -> str:
    """„missing“, „ok“ oder „unreadable“ - wie ``key_state``, für das Webhook-Geheimnis (#1720)."""
    stored = config.get("printful_webhook_secret")
    if not secret_is_configured(stored):
        return "missing"
    try:
        decrypt_secret(stored)
    except RuntimeError:
        return "unreadable"
    return "ok"


async def printful_webhook_secret(db) -> str | None:
    """Das entschlüsselte Webhook-Geheimnis - nur zum Prüfen der Signatur, nie für eine Antwort oder ein Log."""
    config = await load(db)
    if webhook_state(config) != "ok":
        return None
    return decrypt_secret(config["printful_webhook_secret"])


def clean_webhook_secret(raw: Any) -> str:
    secret = str(raw or "").strip().lower()
    low, high = WEBHOOK_SECRET_LENGTHS
    if not low <= len(secret) <= high or len(secret) % 2 or any(char not in "0123456789abcdef" for char in secret):
        raise ShopError(f"Das Webhook-Geheimnis ist ein Hex-Text mit {low} bis {high} Zeichen (aus der Einrichtung "
                        "bei Printful).")
    return secret


async def set_webhook_secret(db, raw: Any, *, actor: dict, reason: Any) -> dict:
    """Webhook-Geheimnis verschlüsselt speichern; ins Protokoll kommt nur „hinterlegt“ bzw. „entfernt“."""
    if raw in (None, ""):
        shop_common.clean_reason(reason, required=True)
        fields = {"printful_webhook_secret": "", "printful_webhook_saved_at": None}
        after = "entfernt"
    else:
        fields = {"printful_webhook_secret": encrypt_secret(clean_webhook_secret(raw)),
                  "printful_webhook_saved_at": now_utc().isoformat()}
        after = "hinterlegt"
    before = "hinterlegt" if webhook_state(await load(db)) != "missing" else "fehlt"
    await _save(db, fields, actor_id=actor["id"])
    await shop_common.record_admin_action(db, "shop.config", actor_id=actor["id"], target_id=SETTINGS_ID,
                                          reason=reason, data={"before": {"printful_webhook": before},
                                                               "after": {"printful_webhook": after}})
    return await load(db)


def clean_key(raw: Any) -> str:
    key = str(raw or "").strip()
    if not MIN_KEY_LENGTH <= len(key) <= MAX_KEY_LENGTH or any(char.isspace() for char in key):
        raise ShopError(f"Der Schlüssel hat {MIN_KEY_LENGTH} bis {MAX_KEY_LENGTH} Zeichen ohne Leerzeichen.")
    return key


async def set_printful_key(db, raw_key: Any, *, actor: dict, reason: Any) -> dict:
    """Schlüssel verschlüsselt speichern. Ins Protokoll kommt nur „hinterlegt“, nie der Wert."""
    key = clean_key(raw_key)
    current = await load(db)
    before = "hinterlegt" if key_state(current) != "missing" else "fehlt"
    await shop_common.record_admin_action(db, "shop.config", actor_id=actor["id"], target_id=SETTINGS_ID,
                                          reason=reason, data={"before": {"printful_key": before},
                                                               "after": {"printful_key": "hinterlegt"}})
    await _save(db, {"printful_api_key": encrypt_secret(key), "printful_key_saved_at": now_utc().isoformat(),
                     "printful_key_saved_by": actor["id"], "printful_last_test": None}, actor_id=actor["id"])
    return await load(db)


async def remove_printful_key(db, *, actor: dict, reason: Any) -> dict:
    """Schlüssel entfernen - der Notschalter geht dabei mit aus: ohne Schlüssel kann nichts gesendet werden."""
    shop_common.clean_reason(reason, required=True)
    current = await load(db)
    if key_state(current) == "missing":
        return current
    before, after = {"printful_key": "hinterlegt"}, {"printful_key": "entfernt"}
    if current["orders_to_printful"]:
        before["orders_to_printful"], after["orders_to_printful"] = True, False
    # Schlüssel leer und Schalter aus in einem Update - nie ein Zwischenstand mit Schalter an ohne Schlüssel.
    await _save(db, {"printful_api_key": "", "printful_key_saved_at": None, "printful_key_saved_by": None,
                     "printful_last_test": None, "orders_to_printful": False}, actor_id=actor["id"])
    await shop_common.record_admin_action(db, "shop.config", actor_id=actor["id"], target_id=SETTINGS_ID,
                                          reason=reason, data={"before": before, "after": after})
    return await load(db)


async def record_test(db, result: dict) -> None:
    """Ergebnis des Verbindungstests merken (Status und Betrieb → Checks) - nur Zeitpunkt, ja/nein und Ursache."""
    await db.settings.update_one(
        {"id": SETTINGS_ID},
        {"$set": {"id": SETTINGS_ID, "printful_last_test": {"at": now_utc().isoformat(), "ok": bool(result.get("ok")),
                                                             "detail": str(result.get("detail") or "")[:200]}}},
        upsert=True)


# ---------------------------------------------------------------- Jahresumsatz (#1701)

def _year_start_utc(year: int) -> str:
    return datetime(year, 1, 1, tzinfo=dolibarr_policy.CLUB_TZ).astimezone(timezone.utc).isoformat()


async def annual_revenue(db, config: dict) -> dict:
    """Shop-Umsatz im laufenden Vereinsjahr (Wiener Kalenderjahr): Summe der eingefrorenen Gesamtbeträge aller
    Bestellungen, die zustande gekommen und nicht storniert oder zurückgegeben sind. Vereinsbestellungen ohne eigene
    Rechnung (#2963) zählen nicht. Mit Grenze: ``warning`` ab ``REVENUE_WARN_PERCENT`` Prozent, ``reached`` ab 100."""
    year = int(dolibarr_policy.club_today()[:4])
    query = {"created_at": {"$gte": _year_start_utc(year), "$lt": _year_start_utc(year + 1)},
             "status": {"$nin": list(REVENUE_EXCLUDED)}, "order_source": {"$nin": list(shop_common.UNBILLED_SOURCES)}}
    rows = await db.shop_orders.aggregate([{"$match": query},
                                           {"$group": {"_id": None, "total": {"$sum": "$frozen.total_cents"}}}]).to_list(1)
    total = int((rows[0].get("total") if rows else 0) or 0)
    limit = config.get("revenue_limit_cents")
    percent = (total * 100 // limit) if limit else None
    warning = None
    if limit and percent >= 100:
        warning = "Die Umsatzgrenze der Buchhaltung ist erreicht – bitte mit der Vereinsbuchhaltung klären (#1701)."
    elif limit and percent >= REVENUE_WARN_PERCENT:
        warning = f"Schon {percent} % der Umsatzgrenze der Buchhaltung erreicht."
    return {"year": year, "total_cents": total, "limit_cents": limit, "percent": percent,
            "reached": bool(limit and percent >= 100), "warning": warning}


# ---------------------------------------------------------------- Ansicht für den Admin

async def _names(db, ids: set) -> dict:
    wanted = sorted(user_id for user_id in ids if user_id)
    if not wanted:
        return {}
    rows = await db.users.find({"id": {"$in": wanted}}, {"_id": 0, "id": 1, "display_name": 1, "username": 1}).to_list(10)
    return {row["id"]: row.get("display_name") or row.get("username") or "unbekannt" for row in rows}


async def admin_view(db, config: dict, *, is_superadmin: bool, can_edit_access: bool,
                     rates_confirmed: bool = False) -> dict:
    """Was die Admin-Seite zeigt - ohne Schlüssel, ohne verschlüsselten Wert."""
    tax = config["tax_cleared"]
    names = await _names(db, {(tax or {}).get("by"), config.get("printful_key_saved_by")})
    state = key_state(config)
    public_lock = None
    if not tax:
        public_lock = NO_TAX_CLEARANCE
    elif not is_superadmin:
        public_lock = ONLY_SUPERADMIN
    stages = [{"key": key, "label": STAGE_LABELS[key], "hint": STAGE_HINTS[key],
               "locked": key == "public" and public_lock is not None,
               "lock_reason": public_lock if key == "public" else None} for key in STAGES]
    return {
        "config": {
            "stage": config["stage"], "stage_label": STAGE_LABELS[config["stage"]],
            "effective_stage": effective_stage(config),
            "orders_to_printful": config["orders_to_printful"],
            "public_markup_cents": config["public_markup_cents"], "member_markup_cents": MEMBER_MARKUP_CENTS,
            "fallback_shipping_cents": config["fallback_shipping_cents"],
            "min_price_cents": config["min_price_cents"],
            "price_tolerance_cents": config["price_tolerance_cents"],
            "cart_max_quantity": config["cart_max_quantity"], "cart_expiry_days": config["cart_expiry_days"],
            "payment_reminder_days": config["payment_reminder_days"],
            "shipping_countries": list(SHIPPING_COUNTRIES),
            # Steuerregeln (#1701): Ergebnis der steuerlichen Klärung, eingefroren je Bestellung.
            "shipping_tax_profile": config["shipping_tax_profile"],
            "invoice_tax_note": config["invoice_tax_note"],
            "revenue_limit_cents": config["revenue_limit_cents"],
            "tax_rates_confirmed": rates_confirmed,
            "tax_cleared": ({"at": tax["at"], "by": names.get(tax.get("by"), "unbekannt"), "reason": tax.get("reason")}
                            if tax else None),
            "printful_key": {"state": state, "saved_at": config["printful_key_saved_at"] if state != "missing" else None,
                             "saved_by": (names.get(config["printful_key_saved_by"], "unbekannt")
                                          if state != "missing" and config["printful_key_saved_by"] else None),
                             "detail": UNREADABLE_KEY if state == "unreadable" else None},
            "printful_last_test": config["printful_last_test"],
            # Webhooks (#1720): nur der Zustand, nie das Geheimnis.
            "printful_webhook": {"state": webhook_state(config), "saved_at": config["printful_webhook_saved_at"]},
            "updated_at": config["updated_at"],
        },
        "stages": stages,
        "tax_profiles": [{"key": key, "label": label} for key, label in TAX_PROFILES.items()],
        "revenue": await annual_revenue(db, config),
        "rights": {"can_set_public": bool(is_superadmin and tax), "can_set_tax": is_superadmin,
                   "can_edit_access": can_edit_access},
        "limits": {"public_markup_cents": MAX_PUBLIC_MARKUP_CENTS, "fallback_shipping_cents": MAX_FALLBACK_SHIPPING_CENTS,
                   "min_price_cents": MAX_MIN_PRICE_CENTS, "price_tolerance_cents": MAX_PRICE_TOLERANCE_CENTS,
                   "cart_max_quantity": MAX_CART_QUANTITY, "cart_expiry_days": MAX_CART_EXPIRY_DAYS,
                   "payment_reminders": MAX_REMINDERS, "payment_reminder_day": MAX_REMINDER_DAY,
                   "invoice_tax_note": MAX_TAX_NOTE_LENGTH, "revenue_limit_cents": MAX_REVENUE_LIMIT_CENTS},
    }
