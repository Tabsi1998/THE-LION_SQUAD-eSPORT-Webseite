"""Shop-Bestellungen (#1703): eingefrorene Bestellungen, Positionen, Ereignisse (nur anhängen) und Warenkörbe.

Einziger Weg, diese Sammlungen zu schreiben. Was eine Bestellung festhält, ändert sich danach nicht mehr:

- ``frozen``: Währung, Summe der Artikel, Vereinsaufschlag, Versand, Gesamtbetrag, Steuerprofil (nur die Referenz aus
  dem Produkt - gerechnet wird hier nichts, #1701), Art des Kaufs und die Zahlungsregeln der Bestellung (#1706).
- ``billing_address`` und ``shipping_address`` getrennt, je mit Quelle und Zeitpunkt (``confirmed_at`` bzw.
  ``captured_at``). Eine spätere Änderung am Profil oder in Dolibarr erreicht die Bestellung nie.
- je Position (``shop_order_items``): Produkt- und Variantenname, SKU, Preis, Aufschlag, Gamertag, Druckdatei-Fassung
  mit Prüfsumme und die Printful-Nummern; druckt das Produkt die Vereinsnummer (#2150), dazu die Nummer
  (``print_number``, vom Server aus der Wunschnummer) und die Einwilligung mit Zeitpunkt und Textfassung.

Idempotenz: der Schlüssel des Aufrufers gilt je Konto (``<konto>:<schlüssel>``, eindeutiger Index). Derselbe Aufruf
noch einmal liefert dieselbe Bestellung, derselbe Schlüssel mit anderem Inhalt ist ein Konflikt.
``printful_external_id`` ist je Bestellung eindeutig - darüber erkennt Printful einen wiederholten Auftrag (#1705).
Höchstens 32 Zeichen, so viele nimmt Printful (#2133).

Ereignisse (``shop_order_events``) werden nur angehängt; es gibt keine Funktion zum Ändern oder Löschen. Ein
einmaliges Ereignis trägt einen festen ``event_key`` (eindeutig je Bestellung), wiederholbare bekommen einen neuen.
Ereignisse und Protokoll tragen nie eine Anschrift.
"""
from __future__ import annotations

import hashlib
import logging
import json
import re
from typing import Any, NoReturn

from pymongo.errors import DuplicateKeyError

from models import new_id, now_utc
from services import shop_catalog, shop_colors, shop_common, shop_config, shop_motifs, shop_options, shop_pricing
from services import shop_order_events, shop_order_status, shop_print_files
from services.log_safe import log_safe
from services.shop_common import SHIPMENT_PERSONAL, ShopConflict, ShopError, assert_no_address, scrub_erased_shipments
from services.shop_fulfillment import FulfillmentProvider, short_external_id

logger = logging.getLogger("tls-arena.shop-orders")

BUYER_KINDS = ("member", "public")
STATUS_LABELS = shop_order_status.LABELS  # Stände und Übergänge: services/shop_order_status.py (#1716)
MAX_LINES = 20
MAX_QUANTITY = 20
MAX_SHIPPING_CENTS = 10_000
KEY = re.compile(r"^[A-Za-z0-9_.:-]{8,128}$")
GAMERTAG = re.compile(r"^[\w .\-]{2,24}$")
PAYMENT_RULE_KEYS = ("dolibarr_payment_term_id", "reminder_days", "overdue_after_days", "cancel_procedure")
LIST_FIELDS = {"_id": 0, "billing_address": 0, "shipping_address": 0, "request_hash": 0, "idempotency_key": 0}
# Ereignisse liegen im Blatt-Modul ``shop_order_events`` (kein Import-Kreis mit der Statusmaschine, #1716) - hier
# weitergereicht, damit bestehende Aufrufer ``shop_orders.append_event``/``events_for`` gleich bleiben.
append_event = shop_order_events.append_event
events_for = shop_order_events.events_for


# Vereinsnummer im Druck (#2150, #1727): der Haken je Position im Checkout. Die Fassung des Texts steht mit Zeitpunkt an
# der Position (``number_consent``); ändert sich der Text, bekommt er eine neue Fassung - alte Bestellungen behalten
# ihre.
NUMBER_CONSENT_VERSION = "2026-10-28"
NUMBER_CONSENT_TEXT = ("Ich willige ein, dass meine Vereinsnummer auf diesen Artikel gedruckt wird. Dafür geht sie als "
                       "Teil der Druckdatei an den Druckdienstleister Printful. Auf dem Artikel ist sie für alle "
                       "sichtbar.")
NUMBER_MEMBERS_ONLY = "die Vereinsnummer gibt es nur für Vereinsmitglieder."
NUMBER_MISSING = ("du hast noch keine Vereinsnummer. Such dir zuerst unter „Meine Mitgliedschaft“ deine Nummer aus - "
                  "dann geht die Bestellung.")
# Sichtbarkeit je Art des Kaufs (#1713, #1714): Mitglieder bestellen „öffentlich“ und „nur Mitglieder“,
# Nicht-Mitglieder nur „öffentlich“. „Nur intern“ (Gewinne, Vereinsbestellungen) geht nie über Warenkorb oder Kasse -
# dafür gibt es später eigene Wege mit ``internal=True`` (#1724, #1726).
# Bestellungen ohne Shop-Rechnung (#2963): bezahlt über eine andere Rechnung (Vereins-T-Shirt über den ersten
# Mitgliedsbeitrag) oder vom Verein selbst. ``shop_billing`` rechnet sie nie ab. Steht in ``shop_common``, damit auch
# die Umsatzwarnung (``shop_config``, #1701) sie ohne Import-Kreis kennt.
UNBILLED_SOURCES = shop_common.UNBILLED_SOURCES
COVERED_BY_KEYS = ("kind", "invoice_ref", "invoice_id", "club_shirt_id")
VISIBLE_FOR = {"member": ("public", "members"), "public": ("public",)}
NOT_VISIBLE = "Position {position}: Diesen Artikel gibt es für dein Konto nicht."
NUMBER_NO_CONSENT = ("für den Druck deiner Vereinsnummer brauchen wir deine Einwilligung - bitte den Haken bei der "
                     "Position setzen.")


def number_consent_terms() -> dict:
    """Text und Fassung des Hakens für die Kasse (#1712) - dieselben Werte, die die Bestellung speichert."""
    return {"version": NUMBER_CONSENT_VERSION, "text": NUMBER_CONSENT_TEXT}


def _lines(raw: Any, *, consent: bool = True) -> list[dict]:
    """Die Positionen geprüft. ``number_consent`` (#2150): der Haken für die Vereinsnummer - nur in der Bestellung
    (``consent``), der Warenkorb lässt ihn weg. Nur ein gesetzter Haken steht in der Position, damit Schlüssel älterer
    Aufrufe gleich bleiben."""
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_LINES:
        raise ShopError(f"Eine Bestellung hat 1 bis {MAX_LINES} Positionen.")
    out = []
    for line in raw:
        if not isinstance(line, dict) or set(line) - {"variant_id", "quantity", "gamertag", "number_consent"}:
            raise ShopError("Position: nur Variante, Menge, Gamertag und Einwilligung für die Vereinsnummer.")
        quantity = line.get("quantity")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or not 1 <= quantity <= MAX_QUANTITY:
            raise ShopError(f"Menge: 1 bis {MAX_QUANTITY}.")
        gamertag = " ".join(str(line.get("gamertag") or "").split()) or None
        if gamertag and not GAMERTAG.match(gamertag):
            raise ShopError("Gamertag: 2 bis 24 Zeichen - Buchstaben, Ziffern, Leerzeichen, Punkt, Binde- und "
                            "Unterstrich.")
        agreed = line.get("number_consent", False)
        if not isinstance(agreed, bool):
            raise ShopError("Einwilligung: ja oder nein.")
        clean = {"variant_id": str(line.get("variant_id") or ""), "quantity": quantity, "gamertag": gamertag}
        if consent and agreed:
            clean["number_consent"] = True
        out.append(clean)
    return out


def check_variant_totals(lines: list[dict], config: dict) -> None:
    """Die Höchstmenge gilt je Variante über alle Positionen (QA #2802) - zwei Positionen derselben Variante umgehen
    sie nicht."""
    limit = config.get("cart_max_quantity") or shop_config.DEFAULT_CART_MAX_QUANTITY
    totals: dict[str, int] = {}
    for line in lines:
        totals[line["variant_id"]] = totals.get(line["variant_id"], 0) + line["quantity"]
    if any(total > limit for total in totals.values()):
        raise ShopError(f"Von einem Artikel gehen höchstens {limit} Stück in eine Bestellung.")


def _payment_rules(raw: Any) -> dict | None:
    if raw is None:
        return None
    if not isinstance(raw, dict) or set(raw) - set(PAYMENT_RULE_KEYS):
        raise ShopError("Zahlungsregeln: unbekannte Angaben.")
    assert_no_address(raw, where="Zahlungsregeln")
    return json.loads(json.dumps(raw))


def _request_hash(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def _without_stamp(address: dict) -> dict:
    return {key: value for key, value in address.items() if key not in ("confirmed_at", "captured_at")}


def _without_stamp_deep(checkout: dict) -> dict:
    """Die Angaben der Kasse ohne Zeitpunkte - ein Reload derselben Bestellung trifft denselben Schlüssel."""
    return {key: value for key, value in checkout.items() if not str(key).endswith("_at")}


async def _existing(db, key: str) -> dict | None:
    return await db.shop_orders.find_one({"idempotency_key": key}, {"_id": 0})


async def _same_order(db, order: dict, request_hash: str) -> tuple[dict, bool]:
    if order.get("request_hash") != request_hash:
        raise ShopConflict("Dieser Bestellschlüssel gehört schon zu einer anderen Bestellung.")
    await append_event(db, order["id"], "order.placed", event_key="placed", actor_id=order.get("user_id"))
    return order, False


def _not_orderable(position: int, product: dict | None, variant: dict | None, reason: str) -> NoReturn:
    """Die Kundschaft liest nur den festen Satz (``NOT_ORDERABLE``); der Grund steht mit Produkt und Variante im Log -
    und, wo er zum Aufbau gehört, in der Vorab-Prüfung der Produktverwaltung."""
    logger.warning("[shop-orders] position not orderable: product=%s variant=%s reason=%s",
                   log_safe((product or {}).get("id")), log_safe((variant or {}).get("id")), log_safe(reason))
    raise ShopError(f"Position {position}: {shop_print_files.NOT_ORDERABLE}")


async def _freeze_legacy_designs(db, product: dict, variant: dict, line: dict, position: int) -> list[dict]:
    """Produkte ohne Printful-Vorlage mit Platzierungen aus #1707 (Design je Farbe, Position in Zoll): je Platzierung die
    Fassung des Motivs für die Shirtfarbe (#2069 Teil A) - wie vor den Druckvorlagen."""
    out = []
    color = " ".join(str(variant.get("color") or "").split()).casefold()
    for row in product.get("placements") or []:
        entry = {"placement": row["key"], "kind": row.get("kind", "design"),
                 "printful_placement": row.get("printful_placement"), "technique": product.get("technique"),
                 "position": dict(row.get("position") or {}), "design_key": None, "version": None, "sha256": None}
        if entry["kind"] == "design":
            key = next((cell["design_key"] for cell in row.get("designs") or []
                        if str(cell.get("color") or "").casefold() == color), None)
            latest = await shop_motifs.file_for_garment(db, key, color=variant.get("color"),
                                                        color_hex=variant.get("color_code")) if key else None
            if not latest:
                _not_orderable(position, product, variant, "keine Druckdatei-Fassung für die Shirtfarbe")
            entry.update(design_key=latest["design_key"], version=latest["version"], sha256=latest["sha256"],
                         variant=latest.get("variant") or "dark")
        elif entry["kind"] == "gamertag" and not line["gamertag"]:
            raise ShopError(f"Position {position}: für dieses Produkt fehlt der Gamertag.")
        out.append(entry)
    return out


async def _print_number(db, product: dict, line: dict, position: int, buyer_kind: str, user_id: str, *,
                        require_consent: bool = True) -> str | None:
    """Die Vereinsnummer einer Position (#2150): nur bei Produkten, die sie drucken, nur für berechtigte Mitglieder mit
    vergebener Wunschnummer (``jersey_numbers.print_number`` - der Server liest sie, nie die Anfrage) und nur mit
    Einwilligung. Sonst eine klare Ablehnung; die Nummer selbst steht in keiner Meldung und keinem Log."""
    from services import jersey_numbers

    if not await shop_print_files.prints_number(db, product):
        # Ein Haken bei einem Produkt ohne Nummer wird still übergangen und nicht gespeichert - etwa, wenn sich der
        # Aufbau zwischen Warenkorb und Kasse geändert hat.
        return None
    if buyer_kind != "member" or not await jersey_numbers.is_eligible(db, user_id):
        raise ShopError(f"Position {position}: {NUMBER_MEMBERS_ONLY}")
    number = await jersey_numbers.print_number(db, user_id)
    if number is None:
        raise ShopError(f"Position {position}: {NUMBER_MISSING}")
    if require_consent and not line.get("number_consent"):
        # Der Haken gehört an die Kasse; der Warenkorb (#1713) prüft nur Berechtigung und Nummer.
        raise ShopError(f"Position {position}: {NUMBER_NO_CONSENT}")
    return number


async def _freeze_designs(db, product: dict, variant: dict, line: dict, position: int, *, user_id: str,
                          order_id: str, item_id: str, mapping: dict | None,
                          number: str | None = None) -> tuple[list[dict], list[dict]]:
    """Je Druckfläche des Produkts genau eine Druckdatei (#2069): die Grunddatei der Farbe oder - mit Gamertag bzw.
    Vereinsnummer (#2150) - eine eigene, zusammengesetzte Datei für diese Position. Dazu die Motiv-Fassungen darin
    (``designs``), damit ihre Adressen für die Bestellung erhalten bleiben (``shop_designs.retention_plan``). So sendet
    der Auftrag an Printful (#2062, #1718) genau, was beim Bestellen galt."""
    if not product.get("placements"):
        return [], []
    if not product.get("printful") and not all(shop_print_files.is_layout(row) for row in product["placements"]):
        return [], await _freeze_legacy_designs(db, product, variant, line, position)
    files, sources = await shop_print_files.freeze_line(
        db, product, variant, gamertag=line["gamertag"], position=position, user_id=user_id, order_id=order_id,
        item_id=item_id, printful_variant_id=(mapping or {}).get("printful_variant_id"), number=number)
    # Die Fassung des Motivs (hell oder dunkel) samt Version - so bleibt ihre Adresse für die Bestellung öffentlich.
    designs = [{"placement": source["placement"], "kind": "design", "design_key": source.get("design_key"),
                "variant": source.get("variant") or "dark", "version": source.get("version"),
                "sha256": source.get("sha256")}
               for source in sources if source.get("source") in ("motif", "design")]
    return files, designs


async def _checked_line(db, line: dict, position: int, buyer_kind: str, config: dict, *,
                        user_id: str | None, require_consent: bool = True, internal: bool = False) -> dict:
    """Die Vorprüfung einer Position - dieselbe für Kasse (``quote_cart``) und Bestellung (``place_order``, #2135):
    veröffentlicht, aktiv, nicht gesperrt, bei Printful lieferbar, Pflichtoptionen gewählt (#2158), Preis übernommen
    und nicht unter dem Mindestpreis, Gamertag nur, wo er erlaubt ist, Vereinsnummer nur mit Berechtigung, Nummer und
    Einwilligung (#2150). Liefert Variante, Produkt, Zuordnung, Preis, Optionen, Aufschlag und die Nummer; es entsteht
    keine Datei."""
    limit = config.get("cart_max_quantity") or shop_config.DEFAULT_CART_MAX_QUANTITY
    if line["quantity"] > limit:
        # Einstellbar im Admin (#1713) - gilt für Warenkorb, Kasse und Bestellung gleich.
        raise ShopError(f"Position {position}: höchstens {limit} Stück.")
    variant = await shop_catalog.get_variant(db, line["variant_id"])
    product = await shop_catalog.get_product(db, variant["product_id"]) if variant else None
    if (not variant or not product or not variant.get("active") or variant.get("blocked_reason")
            or product.get("status") != "active"):
        _not_orderable(position, product, variant, "nicht aktiv, gesperrt oder nicht veröffentlicht")
    if line["gamertag"] and not (buyer_kind == "member" and shop_catalog.allows_gamertag(product)):
        raise ShopError(f"Position {position}: ein Gamertag geht nur für Mitglieder bei Produkten mit Gamertag.")
    mapping = await shop_catalog.printful_variant_for(db, variant["id"])
    if product.get("printful") and (not mapping or mapping.get("in_stock") is not True):
        # Fail-closed (#1709): nur, was Printful zuletzt ausdrücklich als lieferbar gemeldet hat.
        _not_orderable(position, product, variant, "bei Printful nicht als lieferbar gemeldet")
    options: tuple = ()
    if product.get("printful"):
        # Pflichtoptionen von Printful (#2158), etwa die Nahtfarbe - ohne sie lehnt Printful den Auftrag ab.
        try:
            options = shop_options.line_options(product)
        except ShopError:
            _not_orderable(position, product, variant, "Produktoption von Printful fehlt (Schritt 2)")
    unit = variant["price_cents"] if variant.get("price_cents") is not None else product.get("base_price_cents")
    if unit is None:
        _not_orderable(position, product, variant, "kein Preis übernommen")
    if unit < config["min_price_cents"]:
        _not_orderable(position, product, variant, "Preis unter dem Mindestpreis")
    number = await _print_number(db, product, line, position, buyer_kind, user_id, require_consent=require_consent)
    if not internal and product.get("visibility") not in VISIBLE_FOR.get(buyer_kind, ()):
        # Die Sichtbarkeit prüft die Bestellung selbst (QA #2802) - nicht erst Warenkorb oder Route. Zuletzt, damit die
        # genaueren Gründe (Gamertag, Vereinsnummer) zuerst genannt werden; Dateien entstehen hier noch keine.
        raise ShopError(NOT_VISIBLE.format(position=position))
    return {"variant": variant, "product": product, "mapping": mapping or {}, "unit_price_cents": int(unit),
            "options": options, "markup_cents": shop_config.markup_cents(config, buyer_kind, product),
            "quantity": line["quantity"], "number": number}


async def _freeze_line(db, line: dict, position: int, buyer_kind: str, config: dict, *, user_id: str, order_id: str,
                       item_id: str, now: str | None = None, internal: bool = False) -> tuple[dict, dict]:
    """Eine Position einfrieren. Liefert (Position, Vorprüfung) - die Vorprüfung braucht die Schätzung."""
    checked = await _checked_line(db, line, position, buyer_kind, config, user_id=user_id, internal=internal)
    variant, product, mapping = checked["variant"], checked["product"], checked["mapping"] or None
    unit, options, number = checked["unit_price_cents"], checked["options"], checked["number"]
    if not product.get("placements") and product.get("design_key"):
        # Auch hier die Fassung für die Shirtfarbe (#2069 Teil A) - nicht immer die Hauptdatei.
        latest = await shop_motifs.file_for_garment(db, product["design_key"], color=variant.get("color"),
                                                    color_hex=variant.get("color_code"))
        if not latest:
            _not_orderable(position, product, variant, "keine Fassung des Einzel-Designs")
        design = {"design_key": latest["design_key"], "version": latest["version"], "sha256": latest["sha256"]}
        print_files, designs = [], []
    else:
        # Zuletzt, weil hier Dateien entstehen können (Gamertag, Vereinsnummer) - alles Billige ist vorher geprüft.
        print_files, designs = await _freeze_designs(db, product, variant, line, position, user_id=user_id,
                                                     order_id=order_id, item_id=item_id, mapping=mapping,
                                                     number=number)
        design = next(({key: row[key] for key in ("design_key", "version", "sha256")} for row in designs
                       if row["design_key"]), None)
    markup = checked["markup_cents"]
    return {
        "id": item_id, "position": position, "product_id": product["id"], "variant_id": variant["id"],
        "product_title": product["title"], "variant_label": variant["label"], "sku": variant["sku"],
        "quantity": line["quantity"], "unit_price_cents": int(unit), "markup_cents": markup,
        "line_total_cents": line["quantity"] * (int(unit) + markup), "gamertag": line["gamertag"], "design": design,
        "designs": designs, "print_files": print_files,
        # Die Druckflächen des Produkts beim Bestellen (#1719): die Vorab-Prüfung vergleicht gegen diese Liste, nicht
        # gegen das Produkt von heute - eine später ergänzte Fläche blockiert keine offene Bestellung.
        "print_areas": sorted(row["key"] for row in product.get("placements") or []
                              if shop_print_files.is_layout(row) and row.get("key")),
        "printful": ({"variant_id": mapping["printful_variant_id"], "product_id": mapping.get("printful_product_id")}
                     if mapping else None),
        "tax_profile": product.get("tax_profile"),
        # Vereinsnummer (#2150): die gedruckte Nummer und der Nachweis der Einwilligung (Zeitpunkt und Fassung des
        # Texts). Sichtbar nur für das Mitglied und die Finanzen; nie in Ereignissen, Mails oder Logs.
        "print_number": number,
        "number_consent": ({"given_at": now or now_utc().isoformat(), **number_consent_terms()}
                           if number is not None else None),
        # Produktoptionen (#2158) eingefroren - nur bei Produkten, die welche haben.
        **({"product_options": shop_options.frozen(options)} if options else {}),
    }, checked


async def _discard(db, order_id: str) -> None:
    """Eine Bestellung kam nicht zustande: ihre Positionen und eigenen Druckdateien weg - mehrfach aufrufbar. Nur
    solange es keine Bestellzeile gibt (die Positionen gehören dann noch zu niemandem)."""
    if await db.shop_orders.find_one({"id": order_id}, {"_id": 1}):
        return
    await db.shop_order_items.delete_many({"order_id": order_id})
    await shop_print_files.discard_order_files(db, order_id)


async def place_order(db, *, user_id: str, idempotency_key: str, buyer_kind: str, lines: list,
                      shipping_estimate_cents: int | None, billing_address: dict, shipping_address: dict,
                      actor_id: str, payment_rules: dict | None = None,
                      provider: FulfillmentProvider | None = None, checkout: dict | None = None,
                      internal: bool = False, order_source: str | None = None,
                      covered_by: dict | None = None) -> tuple[dict, bool]:
    """Eine Bestellung anlegen und alles einfrieren. Liefert (Bestellung, neu angelegt).

    **Bruttopreis (#2135):** mit ``provider`` schätzt Printful den ganzen Warenkorb (``shop_pricing.order_prices``:
    Ware, Versand, Steuer für das Lieferland, mit den eingefrorenen Druckdateien). Dann zahlen Mitglieder genau diesen
    Betrag, öffentliche Käufe zusätzlich den Aufschlag je Artikel; eingefroren werden die Teile und je Position ihr
    Anteil (``frozen.price_source = "printful_estimate"``). Die Schätzung zählt nicht zum Bestellschlüssel - derselbe
    Aufruf noch einmal liefert die erste Bestellung, ohne Printful zu fragen.

    **Rückfall** (ohne ``provider``, ohne Druckdateien, Printful nicht erreichbar): der übernommene Preis der Variante,
    und den Versand bestimmt die Bestellung selbst (``shop_config.shipping_cents``): der Aufrufer gibt nur die Schätzung
    von Printful oder ``None``. Ohne Schätzung gilt die Ersatzpauschale, fehlt auch die, wird nicht bestellt. 0 € Versand
    nur, wenn die Schätzung ausdrücklich 0 ist (``frozen.price_source = "fallback"``).

    Je Position und Druckfläche wird genau eine Druckdatei eingefroren (#2069) - mit Gamertag eine eigene. Kommt die
    Bestellung nicht zustande, sind diese eigenen Dateien wieder weg (``shop_print_files.discard_order_files``).

    **Sichtbarkeit** (#1714): jede Position muss für die Art des Kaufs sichtbar sein (``VISIBLE_FOR``) - „nur intern“
    nie. Nur ein ausdrücklich interner Weg (``internal=True``, später Vereinsbestellung und Gewinn) übergeht das.
    ``checkout``: was die Kasse festhält (Fassung der Bedingungen, bestätigte Vorschau, Zahlungsziel) - ohne Anschrift.

    **Ohne Shop-Rechnung** (#2963): ``order_source`` aus ``UNBILLED_SOURCES`` (etwa ``"club"``, das Vereins-T-Shirt beim
    Erstbeitritt) bezahlt der Verein bzw. eine andere Rechnung - ``covered_by`` nennt sie (Art, Rechnungsnummer). Die
    Abrechnung legt für solche Bestellungen nie einen Beleg an (``shop_billing``); die Beträge bleiben als Kosten des
    Vereins eingefroren, damit die Prüfung vor der Freigabe vergleichen kann."""
    if not user_id:
        raise ShopError("Ohne Konto keine Bestellung.")
    if not KEY.match(str(idempotency_key or "")):
        raise ShopError("Bestellschlüssel: 8 bis 128 Zeichen aus Buchstaben, Ziffern und _.:-")
    if buyer_kind not in BUYER_KINDS:
        raise ShopError("Unbekannte Art des Kaufs.")
    estimate = shipping_estimate_cents
    if estimate is not None and (isinstance(estimate, bool) or not isinstance(estimate, int)
                                 or not 0 <= estimate <= MAX_SHIPPING_CENTS):
        raise ShopError("Versand: die Schätzung in ganzen Cent, nicht negativ - oder keine.")
    clean_lines = _lines(lines)
    billing = shop_common.billing_address(billing_address)
    shipping = shop_common.shipping_address(shipping_address)
    shop_config.check_shipping_country(shipping["country"])
    rules = _payment_rules(payment_rules)
    if order_source is not None and order_source not in UNBILLED_SOURCES:
        raise ShopError("Unbekannte Herkunft einer Bestellung.")
    if (order_source is None) != (covered_by is None):
        raise ShopError("Eine Bestellung ohne Shop-Rechnung nennt, womit sie bezahlt ist - und nur sie.")
    if covered_by is not None:
        if not isinstance(covered_by, dict) or set(covered_by) - set(COVERED_BY_KEYS) or not covered_by.get("kind"):
            raise ShopError("Bezahlt über: unbekannte Angaben.")
        assert_no_address(covered_by, where="Bezahlt über")
        covered_by = json.loads(json.dumps(covered_by))
    if checkout is not None:
        if not isinstance(checkout, dict):
            raise ShopError("Kasse: unbekannte Angaben.")
        assert_no_address(checkout, where="Kasse")
        checkout = json.loads(json.dumps(checkout))
    key = f"{user_id}:{idempotency_key}"
    request_hash = _request_hash({"user_id": user_id, "buyer_kind": buyer_kind, "lines": clean_lines,
                                  "shipping_estimate_cents": estimate, "billing": _without_stamp(billing),
                                  "shipping": _without_stamp(shipping), "payment_rules": rules,
                                  # Nur wenn gesetzt - Schlüssel älterer Aufrufe bleiben gleich.
                                  **({"checkout": _without_stamp_deep(checkout)} if checkout is not None else {}),
                                  **({"internal": True} if internal else {}),
                                  **({"order_source": order_source, "covered_by": covered_by} if order_source else {})})
    existing = await _existing(db, key)
    if existing:
        return await _same_order(db, existing, request_hash)

    # Die Einstellungen (Aufschlag, Ersatzpauschale) einmal lesen und mit einfrieren - eine spätere Änderung wirkt nicht
    # zurück.
    config = await shop_config.load(db)
    check_variant_totals(clean_lines, config)
    # Ohne Anbieter wie bisher: der Versand steht vor dem Einfrieren fest (keine Pauschale - keine Bestellung).
    shipping_cents = shop_config.shipping_cents(config, estimate) if provider is None else None
    order_id, now = new_id(), now_utc().isoformat()
    # Dateien erzeugen, schätzen und Positionen schreiben gehören zusammen: scheitert eines davon (auch ein
    # abgebrochenes, halb geschriebenes insert_many), räumt diese Bestellung ihre eigenen Positionen und Dateien weg.
    try:
        frozen_lines = [await _freeze_line(db, line, index, buyer_kind, config, user_id=user_id, order_id=order_id,
                                           item_id=new_id(), now=now, internal=internal)
                        for index, line in enumerate(clean_lines, start=1)]
        items = [item for item, _checked in frozen_lines]
        # Dieselbe Grundlage wie die Kasse (``quote_cart``): je Position die Grunddateien der Variante (#2135, B3).
        priced = await shop_pricing.order_prices(db, [checked for _item, checked in frozen_lines], provider=provider,
                                                 shipping_address=shipping)
        if priced is not None:
            shop_pricing.apply_order_prices(items, priced)
        elif shipping_cents is None:
            shipping_cents = shop_config.shipping_cents(config, estimate)
        await db.shop_order_items.insert_many([{"order_id": order_id, "user_id": user_id, **item} for item in items])
    except BaseException:
        await _discard(db, order_id)
        raise
    tax_profiles = {item["tax_profile"] for item in items}
    markup_cents = sum(item["quantity"] * item["markup_cents"] for item in items)
    if priced is not None:
        amounts = shop_pricing.frozen_prices(priced, markup_cents)
    else:
        items_cents = sum(item["quantity"] * item["unit_price_cents"] for item in items)
        amounts = {"items_cents": items_cents, "shipping_cents": shipping_cents, "fees_cents": 0,
                   "shipping_source": shop_pricing.shipping_source(estimate), "delivery": None,
                   "total_cents": items_cents + markup_cents + shipping_cents,
                   "price_source": shop_pricing.SOURCE_FALLBACK, "printful_costs": None, "tax_shares": None}
    order = {
        "id": order_id, "user_id": user_id, "idempotency_key": key, "request_hash": request_hash,
        "status": shop_order_status.PLACED, "status_version": 0, "status_changed_at": now,
        "frozen": {"currency": "EUR", "markup_cents": markup_cents, **amounts,
                   # Steuerprofil für Versand und Zusatzkosten: aus den Steuerregeln (#1701), sonst eines je
                   # Bestellung; mischen Positionen verschiedene, bleibt es offen.
                   "tax_profile": config.get("shipping_tax_profile")
                   or (next(iter(tax_profiles)) if len(tax_profiles) == 1 else None),
                   # Pflichttext der Rechnung (#1701) - eingefroren, eine Änderung gilt nur für neue Bestellungen.
                   **({"tax_note": config["invoice_tax_note"]} if config.get("invoice_tax_note") else {}),
                   "buyer_kind": buyer_kind, "payment_rules": rules},
        "billing_address": billing, "shipping_address": shipping,
        "printful_external_id": short_external_id(), "printful_order_id": None,
        "item_count": len(items), "created_at": now, "updated_at": now,
        **({"checkout": checkout} if checkout is not None else {}),
        **({"order_source": order_source, "covered_by": covered_by} if order_source else {}),
    }
    # Erst die Positionen (oben), dann die Bestellung: gewinnt eine gleichzeitige Anfrage das Rennen um den Schlüssel,
    # räumt diese ihre eigenen (noch zu keiner Bestellung gehörenden) Positionen und Druckdateien weg.
    try:
        await db.shop_orders.insert_one(dict(order))
    except DuplicateKeyError:
        await _discard(db, order_id)
        winner = await _existing(db, key)
        if not winner:
            raise
        return await _same_order(db, winner, request_hash)
    await append_event(db, order_id, "order.placed", event_key="placed", actor_id=actor_id,
                       data={"total_cents": order["frozen"]["total_cents"], "item_count": len(items)})
    if order["frozen"]["shipping_source"] == "fallback":
        # Printful hat nicht geschätzt: die Bestellung läuft mit der Ersatzpauschale weiter, der Kassier sieht es
        # (#1715) - die Abweichung zum echten Versand zeigt die Prüfung vor dem Auslösen.
        await append_event(db, order_id, "order.shipping_fallback", event_key="shipping_fallback", actor_id=actor_id,
                           data={"shipping_cents": order["frozen"]["shipping_cents"]})
    return order, True


async def quote_cart(db, lines: list, *, provider: FulfillmentProvider | None, country: str, zip_code: str,
                     buyer_kind: str = "member", user_id: str | None = None,
                     shipping_estimate_cents: int | None = None, internal: bool = False) -> dict:
    """Der Betrag an der Kasse vor dem Bestellen (#2135, Vertrag für #1712/#1714): Positionen wie im Warenkorb
    (Variante, Menge, Gamertag - nie ein Preis), **dieselbe Vorprüfung** wie ``place_order`` (``_checked_line``:
    lieferbar, Mindestpreis, Pflichtoptionen …) und **dieselbe Grundlage** (``shop_pricing.quote_lines``: je Position
    die Grunddateien der Variante; Rückfall mit derselben Versandregel). So zeigt die Kasse nie einen Betrag, den die
    Bestellung anders einfriert oder ablehnt. Mit ``user_id`` (das Konto an der Kasse) und dem Haken
    ``number_consent`` je Position wie in der Bestellung - auch die Vereinsnummer (#2150) wird gleich geprüft. Es
    entstehen keine Dateien."""
    clean = _lines(lines)
    shop_config.check_shipping_country(country)
    config = await shop_config.load(db)
    check_variant_totals(clean, config)
    rows = [await _checked_line(db, line, position, buyer_kind, config, user_id=user_id, internal=internal)
            for position, line in enumerate(clean, start=1)]
    return await shop_pricing.quote_lines(db, rows, provider=provider, country=country, zip_code=zip_code,
                                          config=config, shipping_estimate_cents=shipping_estimate_cents)


# Aus diesen Ständen darf eine Bestellung ausgelöst werden. ``placed`` bleibt, bis #1718 die Zahlung prüft.
RELEASABLE = (shop_order_status.PLACED, shop_order_status.PAID, shop_order_status.AWAITING_RELEASE)
PRICE_CHANGED_REASON = "Printful schätzt teurer als die Toleranz - die Leitung entscheidet."
STATE_CHANGED = "Der Stand der Bestellung hat sich während der Prüfung geändert - bitte erneut prüfen."
CHECK_EVENTS = {"release": "order.price_checked", "hold": "order.price_changed", "retry": "order.price_check_retry",
                "blocked": "order.price_check_blocked"}


async def recheck_before_release(db, order_id: str, *, provider: FulfillmentProvider, actor_id: str) -> dict:
    """Vor dem Auslösen nach dem Zahlungseingang (#2135, Vertrag für #1718): neu schätzen und mit dem eingefrorenen
    Betrag vergleichen (``shop_pricing.assess``):

    - ``release`` - auslösen (günstiger: die Differenz bleibt beim Verein),
    - ``hold`` - teurer als die Toleranz: Stand „Preis geändert“, die Leitung entscheidet; ebenso, wenn sich der Stand
      während der Prüfung geändert hat (``reason``) - dann nie ``release``,
    - ``retry`` - Printful gerade nicht erreichbar, später erneut,
    - ``blocked`` - so nicht schätzbar (Datei fehlt, Printful lehnt ab): die Leitung muss nachsehen.

    **Atomar:** gelesen werden Stand und Prüfzähler (``price_check_rev``); geschrieben wird nur, wenn beide noch gelten
    und der Stand in ``RELEASABLE`` liegt (``find_one_and_update``). Von zwei gleichzeitigen Prüfungen gibt nur eine
    ``release`` zurück. Jede Prüfung steht an der Bestellung (``price_check``, auch ``retry``/``blocked``) und als
    Ereignis (``CHECK_EVENTS``). Löst selbst nichts aus."""
    order = await get_order(db, order_id)
    if not order:
        raise LookupError("Bestellung nicht gefunden.")
    if order.get("status") == shop_pricing.STATUS_PRICE_CHANGED:
        return {"decision": "hold", "reason": "Die Bestellung wartet schon auf die Leitung (Preis geändert).",
                **(order.get("price_check") or {})}
    status, revision = order.get("status"), int(order.get("price_check_rev") or 0)
    if status not in RELEASABLE:
        return {"decision": "hold", "reason": f"Aus dem Stand „{STATUS_LABELS.get(status, status)}“ wird nicht "
                                              "ausgelöst.", "status": status}
    check = await shop_pricing.assess(db, order, await items_for(db, order_id), provider=provider)
    check.setdefault("at", now_utc().isoformat())
    update: dict = {"price_check": check, "updated_at": check["at"]}
    counters = {"price_check_rev": 1}
    if check["decision"] == "hold":
        # Ein Übergang der Statusmaschine (#1716): erlaubt aus jedem Stand in RELEASABLE, mit Versionszähler.
        update.update(status=shop_order_status.PRICE_CHANGED, status_changed_at=check["at"])
        counters["status_version"] = 1
    rev_filter = {"price_check_rev": revision} if revision else {"price_check_rev": {"$in": [None, 0]}}
    claimed = await db.shop_orders.find_one_and_update(
        {"id": order_id, "status": status, **rev_filter, **shop_order_status.version_filter(
            shop_order_status.version_of(order))},
        {"$set": update, "$inc": counters}, projection={"_id": 0, "id": 1})
    if not claimed:
        # Eine andere Prüfung (oder ein anderer Schritt) war schneller: nie ``release`` auf altem Stand.
        logger.warning("[shop-orders] price check lost the race: order=%s", log_safe(order_id))
        return {"decision": "hold", "reason": STATE_CHANGED, "at": check["at"]}
    event = {key: check[key] for key in ("frozen_cents", "estimate_cents", "difference_cents", "tolerance_cents")
             if key in check}
    if check["decision"] in ("retry", "blocked"):
        event["reason"] = str(check.get("reason") or "")[:200]
    await append_event(db, order_id, CHECK_EVENTS[check["decision"]], actor_id=actor_id, data=event)
    if check["decision"] == "hold":
        # Auch dieser Übergang steht im Statusverlauf (QA #2795) - mit von, nach, Quelle und Version.
        await shop_order_status.record(db, order_id, status, shop_order_status.PRICE_CHANGED,
                                       shop_order_status.version_of(order) + 1, actor_id=actor_id, source="system",
                                       reason=PRICE_CHANGED_REASON)
    if check["decision"] in ("hold", "blocked"):
        logger.warning("[shop-orders] order needs the board: order=%s decision=%s", log_safe(order_id),
                       log_safe(check["decision"]))
    return check


async def get_order(db, order_id: str) -> dict | None:
    return await db.shop_orders.find_one({"id": order_id}, {"_id": 0})


async def items_for(db, order_id: str) -> list[dict]:
    return await db.shop_order_items.find({"order_id": order_id}, {"_id": 0}).sort("position", 1).to_list(MAX_LINES)


async def items_view(db, items: list[dict]) -> list[dict]:
    """Positionen zum Anzeigen (#2105): die gespeicherte Bezeichnung („Black / M“) bleibt, dazu die Bezeichnung wie im
    Admin („Schwarz / M“ bzw. die eigene aus Schritt 2 des Produkts). Keine Änderung an der Bestellung."""
    products: dict[str, dict | None] = {}
    out = []
    for item in items:
        key = item.get("product_id")
        if key and key not in products:
            products[key] = await shop_catalog.get_product(db, key)
        out.append({**item, "variant_display": shop_colors.stored_label(item.get("variant_label"),
                                                                        products.get(key))})
    return out


async def list_orders(db, *, status: str | None = None, limit: int = 200) -> list[dict]:
    """Bestellungen für die Finanzen - ohne Anschriften und ohne Schlüssel."""
    query = {"status": status} if status else {}
    return await db.shop_orders.find(query, LIST_FIELDS).sort("created_at", -1).to_list(limit)


# ---------------------------------------------------------------- Warenkorb

async def save_cart(db, user_id: str, items: list) -> dict:
    """Der Warenkorb eines Kontos ohne Prüfung gegen den Katalog - nur Variante, Menge und Gamertag. Für die Kasse
    gilt ``shop_cart.save`` (#1713): prüft jede Position und liefert die Preise des Servers."""
    if not user_id:
        raise ShopError("Ohne Konto kein Warenkorb.")
    clean = _lines(items, consent=False) if items else []  # die Einwilligung (#2150) gibt es nur im Checkout
    cart = {"user_id": user_id, "items": clean, "updated_at": now_utc().isoformat()}
    await db.shop_carts.update_one({"user_id": user_id}, {"$set": cart}, upsert=True)
    return cart


# ---------------------------------------------------------------- Kontolöschung

ERASED_ADDRESS = "Gelöschter User"


async def anonymize_user(db, user_id: str) -> dict:
    """Kontolöschung (#1731 verfeinert das): Bestellungen behalten Beträge, Positionen und Verlauf für die Buchhaltung -
    die Rechnung selbst liegt in Dolibarr. Anschriften werden bis auf das Land überschrieben, Sendungsnummer und
    Tracking-Link entfernt (#1720), Gamertag und
    Vereinsnummer (#2150) entfernt, der Warenkorb gelöscht. Der Nachweis der Einwilligung (Zeitpunkt, Fassung) bleibt -
    ohne Nummer."""
    now = now_utc().isoformat()
    orders = 0
    # Auch schon gelöschte Bestellungen, an denen noch eine Sendungsnummer hängt: Brach ein früherer Lauf direkt nach
    # dem Setzen von ``anonymized_at`` ab, holt der nächste das Aufräumen der Sendungen nach (#2823).
    open_orders = {"user_id": user_id, "$or": [
        {"anonymized_at": {"$exists": False}},
        *({f"shipments.{key}": {"$exists": True}} for key in SHIPMENT_PERSONAL)]}
    fields = {"_id": 0, "id": 1, "billing_address": 1, "shipping_address": 1, "anonymized_at": 1}
    async for order in db.shop_orders.find(open_orders, fields):
        if not order.get("anonymized_at"):
            update = {"anonymized_at": now, "updated_at": now}
            for field, person in (("billing_address", "name"), ("shipping_address", "recipient")):
                address = order.get(field) or {}
                update[field] = {person: ERASED_ADDRESS, "country": address.get("country"),
                                 "source": address.get("source"), "anonymized": True}
            # Die Sendungen nicht aus dem gelesenen Stand zurückschreiben: Eine gleichzeitige Meldung von Printful
            # (neue Sendung, „zugestellt“) ginge sonst verloren (#2823).
            await db.shop_orders.update_one({"id": order["id"], "anonymized_at": {"$exists": False}},
                                            {"$set": update})
            orders += 1
        # Sendungsnummer und Tracking-Link entfernen - auch aus einer Sendung, die zwischen Lesen und Schreiben kam und
        # deren Webhook ``anonymized_at`` noch nicht gesehen hat (#2821).
        await scrub_erased_shipments(db, order["id"])
    items = await db.shop_order_items.update_many(
        {"user_id": user_id, "$or": [{"gamertag": {"$ne": None}}, {"print_number": {"$ne": None}}]},
        {"$set": {"gamertag": None, "print_number": None}})
    carts = await db.shop_carts.delete_many({"user_id": user_id})
    return {"orders": orders, "items": int(items.modified_count), "carts": int(carts.deleted_count)}
