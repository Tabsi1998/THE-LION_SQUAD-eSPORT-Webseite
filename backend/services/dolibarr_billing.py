"""Rechnungen aus Buchungen in Dolibarr anlegen (#316, #317) und ihren Stand zurücklesen (#321, Anfang).

Ablauf je Auftrag (``billing_orders``, Status ``pending``/``ready``/``waiting_*``):

1. **Geschäftspartner** finden oder anlegen (``ensure_thirdparty``):
   - Mitglied mit bestätigter Zuordnung → der am Mitglied verknüpfte Geschäftspartner (``fk_soc``);
     fehlt er, wird einer angelegt und die Nummer an der Zuordnung gemerkt.
   - Nicht-Mitglied → eigene Sammlung ``billing_customers`` (Konto ↔ Geschäftspartner je Installation).
   - Gibt es in Dolibarr schon einen Geschäftspartner mit derselben E-Mail, den niemand zugeordnet hat,
     wird **nicht** still übernommen: Auftrag wartet auf die Finanzverwaltung (``waiting_review``).
2. **Beleg** anlegen (``create_invoice_for``): erst nachsehen, ob es zu diesem Auftrag schon einen Beleg
   gibt (``ref_ext`` = Auftragskennung) - nach einem Abbruch zwischen Anlegen und Speichern entsteht so
   keine zweite Rechnung. Neue Belege sind **Entwürfe**, außer die Einstellung „gleich freigeben“ ist an.
   Ein freigegebener Beleg bekommt gleich sein **PDF** (#840): Dolibarrs Schnittstelle baut es beim Freigeben nicht
   (das tut nur die Oberfläche) - die Website ruft `PUT /documents/builddoc`. Scheitert das, bleibt der Beleg gültig;
   der Grund steht am Auftrag (`pdf_missing`), der Abgleich versucht es wieder.
3. **Stand zurücklesen** (``sync_invoiced``): Nummer, Status, bezahlt/offen aus Dolibarr in Auftrag und
   Anmeldung. Dolibarr ist führend für den Beleg; die Website für die Buchung.
4. **„Deine Rechnung ist da“** (#841, ``services/invoice_notice``): beim Übergang zur Freigabe - gleich beim Anlegen
   oder später im Abgleich - einmal je Beleg an die Person, die angemeldet hat.

Kein Löschen, keine Zahlungen buchen, keine zweite Rechnung für denselben Auftrag. Eine Gutschrift legt die Website nur
als Entwurf an (#843, mit Schalter) - freigegeben wird sie in Dolibarr.

**Konditionen und Texte (#370):** Jeder Beleg trägt Zahlungsziel, Zahlungsart und Bankkonto aus den
Dolibarr-Einstellungen (``invoice_terms``) - ohne die drei bleibt er Entwurf, auch wenn „gleich
freigeben“ an ist. Jede Zeile nennt den Vorgang (Event oder Turnier mit Datum, Personen und
Begleitpersonen, Team), damit die Rechnung für den Kunden lesbar ist und nicht nur „Leistung“.
Die Finanzverwaltung kann je Auftrag einen Zusatztext ergänzen, solange kein Beleg existiert.
"""
from __future__ import annotations

import html
import logging
import time
from datetime import datetime, timedelta, timezone

from models import new_id, now_utc
from services import money
from services.billing_amounts import invoice_fields, onsite_claim_free, own_registration, paid_cents
from services.billing_facts import booking_facts, source_label
from services.discord_plain_text import _without_tags
from services.dolibarr_client import DolibarrClient, DolibarrError, instance_key, write_capable
from services.dolibarr_links import verified_link
from services.dolibarr_policy import CLUB_TZ

logger = logging.getLogger("tls.billing.dolibarr")

MAX_ATTEMPTS = 5
# Steuersätze je Profil (Österreich). Eine Einstellung `tax_rates` in den Dolibarr-Einstellungen
# überschreibt sie; „none“ ist immer 0.
DEFAULT_TAX_RATES = {"none": 0.0, "standard": 20.0, "reduced": 10.0}
# Zahlungsstände, bei denen sich am Beleg nichts mehr bewegt - der Abgleich liest sie nur einmal am Tag nach.
SETTLED_STATES = ("paid", "paid_reduced", "credited", "abandoned")


class Waiting(Exception):
    """Der Auftrag kann jetzt nicht weiter - der Status sagt, was fehlt."""

    def __init__(self, status: str, note: str):
        self.status = status
        self.note = note
        super().__init__(note)


def ref_ext_for(order: dict) -> str:
    return f"tls-{order['id']}"


def tax_rate_for(settings: dict, profile: str) -> float:
    rates = {**DEFAULT_TAX_RATES, **{k: float(v) for k, v in (settings.get("tax_rates") or {}).items() if k in DEFAULT_TAX_RATES}}
    rates["none"] = 0.0
    return rates.get(profile or "none", 0.0)


# ---------------------------------------------------------------- Konditionen (#370)

TERM_FIELDS = ("invoice_payment_term_id", "invoice_payment_mode_id", "invoice_bank_account_id")
# Dolibarrs Wörterbuch-Codes für die Vorgaben des Vereins: 30 Tage, Banküberweisung.
DEFAULT_TERM_CODE = "30D"
DEFAULT_MODE_CODE = "VIR"
MAX_DESC = 1000
MAX_EXTRA_TEXT = 500
MAX_CLOSE_CODE = 40
MAX_CLOSE_NOTE = 500


def invoice_terms(settings: dict) -> dict:
    """Zahlungsziel, Zahlungsart, Bankkonto - als Dolibarr-Felder des Belegs. Nur gesetzte Werte."""
    def number(key: str) -> int | None:
        try:
            value = int(settings.get(key) or 0)
        except (TypeError, ValueError):
            return None
        return value if value > 0 else None
    term, mode, account = (number(key) for key in TERM_FIELDS)
    payload = {}
    if term:
        payload["cond_reglement_id"] = term
    if mode:
        payload["mode_reglement_id"] = mode
    if account:
        payload["fk_account"] = account
    return payload


def terms_complete(settings: dict) -> bool:
    """Ohne die drei Konditionen wird kein Beleg automatisch freigegeben (#370)."""
    return len(invoice_terms(settings)) == 3


def tax_confirmed(settings: dict) -> bool:
    """Die Steuersätze je Profil hat jemand bewusst bestätigt (#322) - erst dann darf die Website
    Belege von selbst freigeben. Ohne Bestätigung bleibt es beim Entwurf zur Prüfung."""
    return bool(settings.get("tax_confirmed_at"))


def may_auto_validate(settings: dict, order: dict | None = None) -> bool:
    """Gleich freigeben nur mit Schalter, vollständigen Konditionen und bestätigten Steuersätzen. Shop-Belege (#1717)
    zusätzlich nur mit dem Zahlungsziel des Shops und mit Steuerprofil an jeder Zeile - sonst Entwurf."""
    if not (terms_complete(settings) and tax_confirmed(settings)):
        return False
    if (order or {}).get("kind") == "tally":
        return True   # Die Kasse hat jede dieser Rechnungen in der Vorschau gesehen und ausgelöst (#3328) - das ist die Freigabe.
    if not settings.get("invoice_auto_validate"):
        return False
    if (order or {}).get("kind") == "shop":
        return bool(shop_payment_term(settings)) and not (order.get("snapshot") or {}).get("tax_open")
    return True


SHOP_TERM_FIELD = "invoice_shop_payment_term_id"


def shop_payment_term(settings: dict) -> int | None:
    """Das Zahlungsziel für Shop-Rechnungen (#1717, Vorgabe 14 Tage wie an der Kasse) - eigenes Feld, damit Event- und
    Turnierrechnungen ihr Ziel behalten."""
    try:
        value = int(settings.get(SHOP_TERM_FIELD) or 0)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


# ---------------------------------------------------------------- Rechnungs-PDF (#840)

# Sprache des PDFs. Ohne Angabe nimmt Dolibarrs Schnittstelle die Vorgabe des Website-Benutzers - steht die auf
# „automatisch“, entscheidet die Sprache des Browsers, und den gibt es bei der Website nicht: Das PDF käme englisch.
PDF_LANGS = {"de_AT": "Deutsch (Österreich)", "de_DE": "Deutsch (Deutschland)", "de_CH": "Deutsch (Schweiz)",
             "en_US": "Englisch", "": "wie in Dolibarr eingestellt"}
DEFAULT_PDF_LANG = "de_AT"
# Nur freigegebene und bezahlte Belege haben ein PDF nach außen - Entwürfe und aufgegebene nicht.
PDF_STATES = ("validated", "paid")
# Ein gescheiterter Versuch wird im Abgleich höchstens stündlich wiederholt.
PDF_RETRY_MINUTES = 60


def pdf_lang(settings: dict) -> str:
    value = settings.get("invoice_pdf_lang")
    return value if isinstance(value, str) and value in PDF_LANGS else DEFAULT_PDF_LANG


def pdf_error_text(exc: DolibarrError) -> str:
    """Warum das PDF fehlt - als Satz für die Finanzverwaltung."""
    if exc.kind in ("forbidden", "unauthorized"):
        return "Dem Website-Benutzer fehlt in Dolibarr das Recht „Rechnungen erstellen/bearbeiten“ – ohne das baut Dolibarr kein PDF."
    if exc.kind == "not_found":
        return "Dolibarr findet den Beleg oder die erzeugte Datei nicht."
    if exc.status == 500:
        return "Dolibarr konnte das PDF nicht erzeugen – in Dolibarr die PDF-Vorlage für Rechnungen prüfen (Einstellungen → Module → Rechnungen)."
    return exc.text


def has_pdf(invoice: dict) -> bool:
    """Dolibarr merkt sich am Beleg das zuletzt erzeugte Hauptdokument (`last_main_doc`) - steht dort ein PDF, gibt es eins."""
    return str(invoice.get("last_main_doc") or "").strip().lower().endswith(".pdf")


def missing_pdf_query() -> dict:
    """Freigegebene Belege, deren PDF die Website noch nicht bestätigt hat."""
    return {"status": "invoiced", "invoice_status": {"$in": list(PDF_STATES)}, "pdf_built_at": {"$exists": False}}


async def pdf_done(db, query: dict, source: str) -> None:
    """Das PDF ist da - gebaut von der Website („website“) oder schon in Dolibarr vorhanden („dolibarr“)."""
    await db.billing_orders.update_many(query, {"$set": {"pdf_built_at": now_utc().isoformat(), "pdf_source": source},
                                                "$unset": {"pdf_missing": "", "pdf_error": "", "pdf_error_text": "", "pdf_error_at": ""}})


async def ensure_pdf(db, settings: dict, client: DolibarrClient, order: dict, invoice: dict, *, retry_now: bool = False) -> str:
    """Das PDF eines freigegebenen Belegs sicherstellen: „built“, „present“, „failed“, „waiting“ oder „skipped“.

    Gibt es schon eins, passiert nichts; sonst baut Dolibarr es. Scheitert das, hält der Auftrag `pdf_missing` mit Grund
    fest - die Anmeldung bleibt gültig. Der Abgleich versucht es höchstens stündlich wieder; „Fehlende PDFs nachziehen“
    (`retry_now`) sofort."""
    state = _invoice_state(invoice)
    if state["invoice_status"] not in PDF_STATES or not state["invoice_ref"] or not write_capable(settings):
        return "skipped"
    if order.get("pdf_built_at"):
        return "present"
    if has_pdf(invoice):
        await pdf_done(db, {"id": order["id"]}, "dolibarr")
        return "present"
    last = str(order.get("pdf_error_at") or "")
    if last and not retry_now and last > (now_utc() - timedelta(minutes=PDF_RETRY_MINUTES)).isoformat():
        return "waiting"
    try:
        await client.build_invoice_pdf(state["invoice_ref"], lang=pdf_lang(settings))
    except DolibarrError as exc:
        await db.billing_orders.update_one({"id": order["id"]}, {"$set": {
            "pdf_missing": True, "pdf_error": exc.kind, "pdf_error_text": pdf_error_text(exc), "pdf_error_at": now_utc().isoformat(),
        }, "$inc": {"pdf_attempts": 1}})
        logger.warning("[billing] PDF zu Beleg %s nicht erzeugt: %s (%s)", state["invoice_ref"], exc.kind, exc.status)
        return "failed"
    await pdf_done(db, {"id": order["id"]}, "website")
    return "built"


def pdf_summary(counts: dict) -> str:
    """Das Ergebnis von „Fehlende PDFs nachziehen“ in Worten."""
    if not counts["looked"]:
        return "Alle freigegebenen Belege haben ihr PDF."
    parts = []
    if counts["built"]:
        parts.append(f"{counts['built']} {'PDF' if counts['built'] == 1 else 'PDFs'} erzeugt")
    if counts["present"]:
        parts.append(f"{counts['present']} {'hatte' if counts['present'] == 1 else 'hatten'} schon eins")
    if counts["failed"]:
        parts.append(f"{counts['failed']} fehlgeschlagen")
    if counts["skipped"]:
        parts.append(f"{counts['skipped']} in Dolibarr nicht mehr freigegeben")
    text = ", ".join(parts) + "."
    if counts["reasons"]:
        text += " Grund: " + " ".join(counts["reasons"])
    if counts.get("more"):
        text += " Es gibt noch weitere – bitte noch einmal drücken."
    return text


async def build_missing_pdfs(db, settings: dict, client: DolibarrClient, limit: int = 200) -> dict:
    """„Fehlende PDFs nachziehen“: jeden freigegebenen Beleg ohne bestätigtes PDF lesen, ein vorhandenes übernehmen,
    sonst bauen - einmal nach dem Update für die bestehenden Belege; danach erledigt das der Abgleich."""
    counts = {"looked": 0, "built": 0, "present": 0, "failed": 0, "skipped": 0, "reasons": []}
    rows = await db.billing_orders.find(missing_pdf_query(), {"_id": 0, "snapshot": 0}).sort("invoiced_at", 1).to_list(limit)
    for order in rows:
        counts["looked"] += 1
        try:
            invoice = await client.invoice(int(order["invoice_id"]))
        except DolibarrError as exc:
            counts["failed"] += 1
            reason = f"Beleg {order.get('invoice_ref') or order.get('invoice_id')} in Dolibarr nicht lesbar ({exc.text})."
            if reason not in counts["reasons"] and len(counts["reasons"]) < 3:
                counts["reasons"].append(reason)
            continue
        result = await ensure_pdf(db, settings, client, order, invoice, retry_now=True)
        counts[result if result in ("built", "present", "failed") else "skipped"] += 1
        if result == "failed":
            fresh = await db.billing_orders.find_one({"id": order["id"]}, {"_id": 0, "pdf_error_text": 1}) or {}
            reason = fresh.get("pdf_error_text")
            if reason and reason not in counts["reasons"] and len(counts["reasons"]) < 3:
                counts["reasons"].append(reason)
    counts["more"] = len(rows) >= limit
    counts["summary"] = pdf_summary(counts)
    return counts


# ---------------------------------------------------------------- Texte (#370)

def line_context(facts: dict, line: dict) -> str:
    """Der Satz unter der Position, der die Rechnung lesbar macht:
    „Vereinsausflug am 31.10.2026 – 2 Personen (Paula Muster + 1 Begleitperson)“."""
    head = facts.get("name") or ""
    if facts.get("date"):
        head = f"{head} am {facts['date']}"
    quantity = int(line.get("quantity") or 1)
    per_person = line.get("basis") == "per_person"
    person = facts.get("person") or ""
    if facts.get("kind") == "tally":
        return head   # „Silvester am 31.12.2026“ - die Person steht im Adressfeld (#3328)
    if facts.get("kind") == "shop":
        return head   # „Shop-Bestellung LSW-… am 09.12.2026“ - nie eine Person oder ein Gamertag (#1717)
    if facts.get("kind") == "tournament":
        team = f"Team {facts['team']}" if facts.get("team") else person
        who = f"{team}, {quantity} Spieler" if per_person and quantity > 1 else team
    elif per_person and quantity > 1:
        companions = int(facts.get("companions") or 0)
        extra = f" + {companions} Begleitperson{'' if companions == 1 else 'en'}" if companions else ""
        who = f"{quantity} Personen ({person}{extra})" if person else f"{quantity} Personen"
    else:
        who = person
    return f"{head} – {who}" if who else head


def invoice_lines(snapshot: dict, settings: dict, facts: dict | None = None, extra_text: str = "") -> list[dict]:
    """Positionen des Snapshots als Dolibarr-Rechnungszeilen. Beträge sind Brutto; ohne Steuer ist
    netto = brutto. Mit Steuerprofil wird der Nettopreis auf sechs Stellen gerechnet - Dolibarr
    rundet den Bruttobetrag selbst, deshalb bleibt der Entwurf zur Prüfung.

    Jede Zeile: Bezeichnung – Beschreibung, darunter der Vorgang (#370); der Zusatztext der
    Finanzverwaltung steht unter der ersten Zeile."""
    lines = []
    for index, line in enumerate(snapshot.get("positions") or []):
        gross = int(line.get("unit_cents") or 0) / 100
        rate = tax_rate_for(settings, line.get("tax_profile") or "none")
        net = gross if rate == 0 else round(gross / (1 + rate / 100), 6)
        desc = line.get("label") or "Position"
        if line.get("description"):
            desc = f"{desc} – {line['description']}"
        if facts:
            context = line_context(facts, line)
            if context:
                desc = f"{desc}\n{context}"
        if index == 0 and (extra_text or "").strip():
            desc = f"{desc}\n{extra_text.strip()}"
        # Shop-Waren (#1717) und Getränke (#3328) sind Typ 0, alles andere Leistungen.
        entry = {"desc": desc[:MAX_DESC], "subprice": net, "qty": int(line.get("quantity") or 1), "tva_tx": rate,
                 "product_type": 0 if line.get("product_type") == 0 else 1}
        if line.get("dolibarr_product_id"):
            entry["fk_product"] = int(line["dolibarr_product_id"])
        lines.append(entry)
    return lines


def invoice_text_preview(order: dict, settings: dict, facts: dict) -> list[str]:
    """Die Zeilentexte, wie sie auf den Beleg kämen - für die Finanzübersicht vor dem Anlegen."""
    return [line["desc"] for line in invoice_lines(order.get("snapshot") or {}, settings, facts, order.get("invoice_extra_text") or "")]


def invoice_payload(order: dict, socid: int, settings: dict, *, facts: dict, person: str) -> dict:
    snapshot = order.get("snapshot") or {}
    shop = order.get("kind") == "shop"
    note = source_label(facts) if shop or order.get("kind") == "tally" else f"Anmeldung: {source_label(facts)} – {person}"
    if shop and (snapshot.get("tax_note") or "").strip():
        note = f"{note}\n{snapshot['tax_note'].strip()}"   # Pflichttext der Steuerregeln (#1701)
    if (order.get("invoice_extra_text") or "").strip():
        note = f"{note}\n{order['invoice_extra_text'].strip()}"
    payload = {
        "socid": int(socid),
        "type": 0,
        "date": int(time.time()),
        "ref_ext": ref_ext_for(order),
        "note_public": note[:MAX_DESC],
        "lines": invoice_lines(snapshot, settings, facts, order.get("invoice_extra_text") or ""),
        **invoice_terms(settings),
        # Shop (#1717): das Zahlungsziel des Shops. Fehlt es, kein Ziel aus den Event-Angaben - der Beleg bleibt Entwurf.
        **({"cond_reglement_id": shop_payment_term(settings)} if shop and shop_payment_term(settings) else {}),
    }
    if shop and not shop_payment_term(settings):
        payload.pop("cond_reglement_id", None)
    return payload


# ---------------------------------------------------------------- Leistungen aus Dolibarr

def service_view(product: dict) -> dict | None:
    """Was das Event-Formular von einer Dolibarr-Leistung braucht: Nummer, Name, Bruttopreis in Cent, Steuerprofil."""
    try:
        product_id = int(product.get("id"))
    except (TypeError, ValueError):
        return None
    status = product.get("status")
    if product_id < 1 or (status is not None and str(status) == "0"):
        return None   # nicht verkaufbar
    rate = float(product.get("tva_tx") or 0)
    ttc = product.get("price_ttc")
    if ttc in (None, ""):
        # Netto mal Steuersatz in Decimal (#1908): float machte aus 0,935 schon mal 0,93499…
        ttc = money.to_decimal(product.get("price") or 0) * (1 + money.to_decimal(product.get("tva_tx") or 0) / 100)
    cents = money.to_cents(ttc)
    profile = "none" if rate == 0 else next((name for name, value in DEFAULT_TAX_RATES.items() if name != "none" and abs(value - rate) < 0.01), "standard")
    return {
        "id": product_id,
        "ref": str(product.get("ref") or ""),
        "label": str(product.get("label") or product.get("ref") or f"Leistung {product_id}"),
        "description": str(product.get("description") or "").strip()[:500],
        "amount_cents": max(0, cents),
        "tax_rate": rate,
        "tax_profile": profile,
    }


# ---------------------------------------------------------------- Geschäftspartner

async def customer_for_user(db, settings: dict, user_id: str) -> dict | None:
    return await db.billing_customers.find_one({"user_id": user_id, "instance": instance_key(settings)}, {"_id": 0})


async def remember_customer(db, settings: dict, user_id: str, thirdparty_id: int, source: str, actor_id: str | None = None) -> None:
    await db.billing_customers.update_one(
        {"user_id": user_id, "instance": instance_key(settings)},
        {"$set": {"thirdparty_id": int(thirdparty_id), "source": source, "confirmed_by": actor_id, "updated_at": now_utc().isoformat()},
         "$setOnInsert": {"id": new_id(), "user_id": user_id, "instance": instance_key(settings), "created_at": now_utc().isoformat()}},
        upsert=True,
    )


async def _shop_party(db, order: dict) -> dict | None:
    """Für einen neuen Geschäftspartner zu einer Shop-Bestellung (#1717): Name und Anschrift aus der an der Kasse
    bestätigten Rechnungsanschrift - nicht der Anzeigename des Kontos. Ein bestehender Geschäftspartner wird nie geändert."""
    if order.get("kind") != "shop":
        return None
    shop_order = await db.shop_orders.find_one({"id": order.get("registration_id")}, {"_id": 0, "billing_address": 1})
    address = (shop_order or {}).get("billing_address") or {}
    if not address.get("name") or address.get("anonymized"):
        return None
    street = ", ".join(part for part in (address.get("street"), address.get("street2")) if part)
    return {"name": address.get("company") or address["name"], "address": street, "zip": address.get("zip") or "",
            "town": address.get("city") or ""}


async def ensure_thirdparty(db, settings: dict, client: DolibarrClient, user: dict, *, new_party: dict | None = None) -> int:
    """Der Geschäftspartner der Person - gefunden, am Mitglied gelesen oder neu angelegt. Sonst `Waiting`.
    ``new_party`` (Shop): Name und Anschrift, falls ein neuer angelegt wird."""
    link = await verified_link(db, settings, user["id"])
    if link and link.get("thirdparty_id"):
        return int(link["thirdparty_id"])
    known = await customer_for_user(db, settings, user["id"])
    if known and known.get("thirdparty_id"):
        return int(known["thirdparty_id"])
    if link and link.get("member_id"):
        member = await client.core_member(int(link["member_id"]))
        socid = int(member.get("fk_soc") or member.get("socid") or 0)
        if socid > 0:
            await db.dolibarr_links.update_one({"id": link["id"]}, {"$set": {"thirdparty_id": socid, "thirdparty_source": "member", "updated_at": now_utc().isoformat()}})
            return socid
    email = str(user.get("email") or "").strip()
    if email:
        clashes = await client.thirdparties_by_email(email)
        if clashes:
            ids = ", ".join(str(row.get("id")) for row in clashes[:3])
            raise Waiting("waiting_review", f"In Dolibarr gibt es schon einen Geschäftspartner mit dieser E-Mail (Nr. {ids}). Bitte in der Finanzübersicht zuordnen oder neu anlegen lassen.")
    name = str((new_party or {}).get("name") or user.get("display_name") or user.get("username") or "Website-Konto").strip()
    address = {key: value for key, value in (new_party or {}).items() if key != "name" and value}
    socid = await client.create_thirdparty(name=name, email=email or None, note=f"Angelegt von der Website für Konto {user['id']}", **address)
    if link:
        await db.dolibarr_links.update_one({"id": link["id"]}, {"$set": {"thirdparty_id": socid, "thirdparty_source": "created", "updated_at": now_utc().isoformat()}})
    else:
        await remember_customer(db, settings, user["id"], socid, "created")
    return socid


async def assign_thirdparty(db, settings: dict, client: DolibarrClient, user_id: str, thirdparty_id: int, actor_id: str) -> dict:
    """Finanzverwaltung ordnet einen bestehenden Geschäftspartner zu - nach Prüfung, dass es ihn gibt."""
    party = await client.thirdparty(thirdparty_id)
    link = await verified_link(db, settings, user_id)
    if link:
        await db.dolibarr_links.update_one({"id": link["id"]}, {"$set": {"thirdparty_id": int(thirdparty_id), "thirdparty_source": "admin", "updated_at": now_utc().isoformat()}})
    else:
        await remember_customer(db, settings, user_id, int(thirdparty_id), "admin", actor_id)
    return {"id": int(party["id"]), "name": party.get("name")}


# ---------------------------------------------------------------- Belege

def _cents(value) -> int | None:
    """Ein Dolibarr-Betrag in Cent, kaufmännisch gerundet (#1908) - leer oder unlesbar: ``None``."""
    if value in (None, ""):
        return None
    try:
        return money.to_cents(value)
    except ValueError:
        return None


def _day(value) -> str:
    """Ein Dolibarr-Datum (Unix-Sekunden oder Text) als Wiener Tag, sonst leer."""
    if value in (None, "", 0, "0"):
        return ""
    try:
        return datetime.fromtimestamp(int(value), tz=timezone.utc).astimezone(CLUB_TZ).strftime("%Y-%m-%d")
    except (TypeError, ValueError, OverflowError):
        return str(value)[:10]


def _moment(value) -> str:
    """Ein Zeitpunkt aus Dolibarr (Unix-Sekunden) als UTC-ISO wie ``now_utc().isoformat()`` - zum Vergleich mit dem Verlauf des
    Auftrags (#2250). Unlesbar oder leer: leer, dann gibt es kein Datum."""
    if value in (None, "", 0, "0"):
        return ""
    try:
        return datetime.fromtimestamp(int(value), tz=timezone.utc).isoformat()
    except (TypeError, ValueError, OverflowError):
        return ""


def payment_state_for(invoice_status: str, total_cents: int | None, remaining_cents: int | None, due_on: str, *, credited_cents: int = 0,
                      today: str | None = None, paid: bool = False) -> str:
    """Der fachliche Zahlungsstand eines Belegs (#321): offen, teilweise bezahlt, bezahlt, bezahlt mit Abzug,
    überfällig, Überzahlung, gutgeschrieben, aufgegeben - aus Status, Summe, Rest und Zahlungsziel.

    „Bezahlt (mit Abzug)“ (#2226): Dolibarr rechnet ``remaintopay`` als Summe minus Zahlungen und Gutschriften. Schließt
    jemand den Beleg mit Abzug, bleibt dort ein Rest stehen - offen ist er trotzdem nicht mehr. ``paid`` ist ``paye=1``."""
    if invoice_status == "draft":
        return "draft"
    if invoice_status == "abandoned":
        return "abandoned"
    total = total_cents or 0
    if credited_cents and total and credited_cents >= total:
        return "credited"
    settled = paid or invoice_status == "paid"
    if remaining_cents is None:
        return "paid" if settled else "open"
    if remaining_cents < 0:
        return "overpaid"
    if remaining_cents == 0:
        return "paid"
    if settled:
        return "paid_reduced"
    if remaining_cents < total:
        return "partial"
    today = today or datetime.now(CLUB_TZ).strftime("%Y-%m-%d")
    if due_on and due_on < today:
        return "overdue"
    return "open"


def plain_close_note(value) -> str:
    """Die Anmerkung vom Abschluss als reiner Text mit fester Länge (#2226): freier Text aus Dolibarr, kann auch HTML tragen."""
    text = html.unescape(_without_tags(str(value or "")))
    lines = (" ".join("".join(ch for ch in line if ch.isprintable()).split()) for line in text.splitlines())
    return "\n".join(line for line in lines if line)[:MAX_CLOSE_NOTE]


def _close_fields(invoice: dict) -> dict:
    """Grund und Anmerkung des Abschlusses (#2226). Laut Dolibarr-Quellcode gehören sie zur Antwort; fehlen sie doch, steht
    nichts im Stand - dann bleibt es bei „bezahlt mit Abzug“ ohne Grund, ohne Fehler, und ein schon gelesener Grund bleibt."""
    if "close_code" not in invoice and "close_note" not in invoice:
        return {}
    return {"close_code": str(invoice.get("close_code") or "").strip()[:MAX_CLOSE_CODE], "close_note": plain_close_note(invoice.get("close_note"))}


def _invoice_state(invoice: dict, *, credit_notes: list[dict] | None = None, today: str | None = None) -> dict:
    status = int(invoice.get("statut") if invoice.get("statut") is not None else invoice.get("status") or 0)
    paid = bool(int(invoice.get("paye") or 0)) or status == 2
    remaining = invoice.get("remaintopay")
    invoice_status = {0: "draft", 1: "validated", 2: "paid", 3: "abandoned"}.get(status, str(status))
    total_cents, remaining_cents = _cents(invoice.get("total_ttc")), _cents(remaining)
    notes = [{"id": int(row.get("id") or 0), "ref": row.get("ref") or "", "total_cents": abs(_cents(row.get("total_ttc")) or 0),
              "status": {0: "draft", 1: "validated", 2: "paid", 3: "abandoned"}.get(int(row.get("statut") or row.get("status") or 0), "draft"),
              **({"at": at} if (at := _moment(row.get("date_validation") or row.get("date_creation"))) else {})}
             for row in credit_notes or []]
    credited = sum(note["total_cents"] for note in notes if note["status"] != "draft")
    due_on = _day(invoice.get("date_lim_reglement"))
    return {
        "invoice_id": int(invoice["id"]),
        "invoice_ref": invoice.get("ref") or "",
        "invoice_status": invoice_status,
        "invoice_type": int(invoice.get("type") or 0),
        "paid": paid,
        "remaining": float(remaining) if remaining not in (None, "") else None,
        "total": float(invoice.get("total_ttc") or 0) if invoice.get("total_ttc") not in (None, "") else None,
        # Der Betrag laut Dolibarr - getrennt vom eingefrorenen Preis (`total_cents` am Auftrag), der nie mitgeht.
        "remote_total_cents": total_cents,
        "remaining_cents": remaining_cents,
        "due_on": due_on,
        "credit_notes": notes,
        "payment_state": payment_state_for(invoice_status, total_cents, remaining_cents, due_on, credited_cents=credited, today=today, paid=paid),
        "remote_socid": int(invoice.get("socid") or 0) or None,
        **_close_fields(invoice),
    }


def payment_view(row: dict) -> dict:
    """Eine Zahlung aus Dolibarrs Liste - Betrag in Cent, Tag, Art, Referenz. Keine Bankdaten."""
    return {"amount_cents": _cents(row.get("amount")) or 0, "date": _day(row.get("date")) if str(row.get("date") or "").isdigit() else str(row.get("date") or "")[:10],
            "type": str(row.get("type") or ""), "ref": str(row.get("ref") or row.get("num") or "")[:60]}


async def _note_close_change(db, order: dict, state: dict) -> None:
    """Grund oder Anmerkung haben sich in Dolibarr geändert: ein Eintrag im Verlauf. Er nennt den Grund, nie den freien Text -
    der steht einmal am Auftrag, wo die Kontolöschung ihn findet."""
    if "close_code" not in state:
        return
    code, previous = state["close_code"], order.get("close_code") or ""
    note_changed = "close_note" in state and state["close_note"] != (order.get("close_note") or "")
    if code == previous and not note_changed:
        return
    await db.audit_logs.insert_one({"id": new_id(), "action": "billing.invoice.close", "target_id": order["id"], "actor_id": None,
                                    "data": {"registration_id": order.get("registration_id"), "close_code": code, "previous_code": previous, "note_changed": note_changed},
                                    "created_at": now_utc().isoformat()})


async def _mark_invoiced(db, order: dict, state: dict, *, payments: list[dict] | None = None, read_at: str | None = None) -> None:
    """Den gelesenen Stand an Auftrag und Anmeldung schreiben. ``read_at``: wann das Lesen begann - eine Rückkehr danach (neues
    ``resync_due_at``, #2250) bleibt vorgemerkt, der nächste Abgleich liest dann noch einmal."""
    now = now_utc().isoformat()
    await _note_close_change(db, order, state)
    fields = {key: value for key, value in state.items() if key != "remote_socid"}
    await db.billing_orders.update_one({"id": order["id"]}, {"$set": {
        "status": "invoiced", "note": "", **fields, "invoiced_at": order.get("invoiced_at") or now, "synced_at": now, "updated_at": now,
        **({"payments": payments} if payments is not None else {}),
        **({"paid_at": now} if state.get("paid") and not order.get("paid_at") else {}),
    }, "$unset": {"sync_error": "", "sync_error_at": ""},
        # Zahlungen neu gelesen: eine schon vorbereitete Erstattung rechnet neu (#1034, ``billing_orders.add_refund``).
        "$inc": {"money_rev": 1}})
    await db.billing_orders.update_one({"id": order["id"], "resync_due_at": {"$lte": read_at or now}}, {"$unset": {"resync_due_at": ""}})
    collection = {"event": db.event_registrations, "tournament": db.tournament_registrations}.get(order.get("kind"))
    if collection is not None:
        await collection.update_one(own_registration(order), {"$set": invoice_fields(state)})
    # Shop (#1717): Nummer und Zahlungsstand trägt der Rechnungs-Job an die Bestellung (``shop_billing.sync_orders``).


# ---------------------------------------------------------------- Startgeld vor Ort (#2869)
# Vor Ort bezahlt: der Beleg ist eine Rechnung an die zahlende Person, gleich freigegeben und als bezahlt gebucht - bar auf
# das Kassakonto, Karte auf das Bankkonto. Die Konten pflegt der Kassier unter Rechnungsangaben; für Karte gilt ohne eigenes
# Konto das Bankkonto der Rechnungen.

ONSITE_CASH_FIELD = "onsite_cash_account_id"
ONSITE_CARD_FIELD = "onsite_card_account_id"
ONSITE_PAYMENT_CODES = {"cash": "LIQ", "card": "CB"}
ONSITE_METHOD_TEXT = {"cash": "bar", "card": "mit Karte"}


def onsite_account(settings: dict, method: str | None) -> int | None:
    keys = (ONSITE_CASH_FIELD,) if method == "cash" else (ONSITE_CARD_FIELD, "invoice_bank_account_id")
    for key in keys:
        try:
            value = int(settings.get(key) or 0)
        except (TypeError, ValueError):
            value = 0
        if value > 0:
            return value
    return None


async def _onsite_terms(settings: dict, client: DolibarrClient, order: dict) -> dict:
    """Zahlart und Konto für den Beleg vor Ort - fehlt etwas, wartet der Auftrag mit einem Satz, was zu tun ist."""
    method = (order.get("onsite") or {}).get("method")
    if not tax_confirmed(settings):
        raise Waiting("waiting_write_access", "Belege vor Ort werden gleich freigegeben – dazu müssen die Steuersätze bestätigt sein (Rechnungsangaben).")
    account = onsite_account(settings, method)
    if not account:
        raise Waiting("waiting_write_access", "Für Zahlungen vor Ort fehlt das Konto (Rechnungsangaben: Kassakonto bzw. Konto für Kartenzahlungen).")
    code = ONSITE_PAYMENT_CODES.get(method or "")
    for row in await client.payment_types() or []:
        if str(row.get("code") or "").upper() == code and str(row.get("id") or "").isdigit():
            return {"mode_reglement_id": int(row["id"]), "fk_account": account}
    raise Waiting("waiting_write_access", f"In Dolibarr fehlt die Zahlungsart „{code}“ ({ONSITE_METHOD_TEXT.get(method or '', '')}) oder sie ist nicht lesbar.")


def _onsite_timestamp(order: dict) -> int:
    try:
        moment = datetime.fromisoformat(str((order.get("onsite") or {}).get("paid_at")))
    except (TypeError, ValueError):
        moment = now_utc()
    return int((moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)).timestamp())


async def settle_onsite(client: DolibarrClient, order: dict, invoice: dict, terms: dict) -> dict:
    """Den Beleg vor Ort fertig machen: freigeben und die Zahlung buchen - genau einmal. Jeder Versuch liest vorher, was in
    Dolibarr schon da ist; liegt schon eine (Teil-)Zahlung da, bucht die Website nichts dazu - den Rest entscheidet ein Mensch."""
    invoice_id = int(invoice["id"])
    if str(invoice.get("statut", invoice.get("status"))) == "0":
        await client.validate_invoice(invoice_id)
        invoice = await client.invoice(invoice_id)
    if str(invoice.get("paye") or "0") == "1":
        return invoice
    total = round(float(invoice.get("total_ttc") or 0) * 100)
    paid = round(sum(float(row.get("amount") or 0) for row in await client.invoice_payments(invoice_id)) * 100)
    if paid > 0 or total <= 0:
        return invoice
    method = (order.get("onsite") or {}).get("method") or ""
    await client.add_invoice_payment(invoice_id, {
        "datepaye": _onsite_timestamp(order), "paymentid": terms["mode_reglement_id"], "closepaidinvoices": "yes",
        "accountid": terms["fk_account"], "num_payment": "", "comment": f"Startgeld vor Ort {ONSITE_METHOD_TEXT.get(method, '')}".strip()[:250]})
    return await client.invoice(invoice_id)


async def create_invoice_for(db, settings: dict, client: DolibarrClient, order: dict) -> dict:
    """Der Beleg zu einem Auftrag - vorhandenen übernehmen, sonst anlegen. Gibt den Stand zurück."""
    user = await db.users.find_one({"id": order["user_id"]}, {"_id": 0, "id": 1, "display_name": 1, "username": 1, "email": 1})
    if not user:
        raise Waiting("failed", "Das Konto der Person gibt es nicht mehr.")
    onsite_terms = await _onsite_terms(settings, client, order) if order.get("onsite") else None
    socid = await ensure_thirdparty(db, settings, client, user, new_party=await _shop_party(db, order))
    existing = await client.invoices_by_ref_ext(ref_ext_for(order))
    if existing:
        invoice = await client.invoice(int(existing[0]["id"]))
        if onsite_terms:
            invoice = await settle_onsite(client, order, invoice, onsite_terms)
        await ensure_pdf(db, settings, client, order, invoice)
        return _invoice_state(invoice)
    if order.get("kind") == "shop":
        # Sicherheitsnetz (#1717): eine inzwischen stornierte oder abgelaufene Bestellung bekommt keinen neuen Beleg -
        # ein schon angelegter (oben über ``ref_ext`` gefunden) bleibt und wird zum Prüffall.
        shop_order = await db.shop_orders.find_one({"id": order.get("registration_id")}, {"_id": 0, "status": 1})
        if not shop_order or shop_order.get("status") in ("cancelled", "expired"):
            raise Waiting("cancelled", "Die Bestellung ist storniert oder abgelaufen – keine Rechnung.")
    facts = await booking_facts(db, order)
    if not facts.get("person"):
        facts["person"] = user.get("display_name") or user.get("username") or ""
    payload = invoice_payload(order, socid, settings, facts=facts, person=user.get("display_name") or user.get("username") or "")
    if onsite_terms:
        # Vor Ort (#2869): Tag der Zahlung, Zahlart und Konto der Zahlung - der Beleg ist gleich bezahlt.
        payload.update(onsite_terms, date=_onsite_timestamp(order))
    invoice_id = await client.create_invoice(payload)
    # Sofort merken: Ab hier gibt es den Beleg - ein Abbruch darf keinen zweiten erzeugen.
    await db.billing_orders.update_one({"id": order["id"]}, {"$set": {"invoice_id": invoice_id, "thirdparty_id": socid, "updated_at": now_utc().isoformat()}})
    # Freigeben nur mit vollständigen Konditionen (#370) und bestätigten Steuersätzen (#322) -
    # sonst bleibt der Beleg Entwurf zur Prüfung.
    if onsite_terms:
        invoice = await settle_onsite(client, order, await client.invoice(invoice_id), onsite_terms)
    else:
        if may_auto_validate(settings, order):
            await client.validate_invoice(invoice_id)
        invoice = await client.invoice(invoice_id)
    # Das PDF gleich mitbauen (#840) - beim Freigeben über die Schnittstelle entsteht keins.
    await ensure_pdf(db, settings, client, order, invoice)
    return _invoice_state(invoice)


async def _notice(db, order_id: str, previous_status: str | None, state: dict) -> bool:
    """„Deine Rechnung ist da“ (#841) vormerken und, sobald das PDF da ist, schicken - nie ein Abbruch für den Beleg."""
    from services import invoice_notice

    try:
        await invoice_notice.mark_due(db, order_id, previous_status, state)
        return await invoice_notice.send_due(db, order_id)
    except Exception as exc:
        logger.warning("[billing] Meldung zu Auftrag %s nicht verschickt: %s", order_id, exc)
        return False


async def process_order(db, settings: dict, client: DolibarrClient, order: dict) -> str:
    """Einen Auftrag bis zum Beleg bringen. Gibt den neuen Status zurück.

    Vor Ort (#2869): erst den Auftrag beanspruchen - solange der Job daran arbeitet, lässt er sich nicht zurücknehmen
    (``tournament_onsite_fees.undo_payment``), und ein schon zurückgenommener wird nicht mehr gebucht. Dasselbe gilt für
    Rechnungen der Getränke-Strichliste (#3328, ``event_tally_settle.require_revocable``)."""
    if not order.get("onsite") and order.get("kind") != "tally":
        return await _process_order(db, settings, client, order)
    claim = now_utc().isoformat()
    claimed = await db.billing_orders.update_one({"id": order["id"], "status": {"$ne": "cancelled"}, **onsite_claim_free()},
                                                 {"$set": {"onsite_claim_at": claim}})
    if claimed.modified_count != 1:
        return "pending"
    try:
        return await _process_order(db, settings, client, order)
    finally:
        await db.billing_orders.update_one({"id": order["id"], "onsite_claim_at": claim}, {"$unset": {"onsite_claim_at": ""}})


async def _process_order(db, settings: dict, client: DolibarrClient, order: dict) -> str:
    try:
        state = await create_invoice_for(db, settings, client, order)
    except Waiting as waiting:
        await db.billing_orders.update_one({"id": order["id"]}, {"$set": {"status": waiting.status, "note": waiting.note, "updated_at": now_utc().isoformat()}})
        return waiting.status
    except DolibarrError as exc:
        attempts = int(order.get("attempts") or 0) + 1
        status = "failed" if attempts >= MAX_ATTEMPTS else "pending"
        note = f"Dolibarr: {exc.text}" + ("" if status == "pending" else f" – nach {attempts} Versuchen aufgegeben; „Erneut versuchen“ startet neu.")
        await db.billing_orders.update_one({"id": order["id"]}, {"$set": {"status": status, "note": note, "attempts": attempts, "last_error": exc.kind, "updated_at": now_utc().isoformat()}})
        logger.warning("[billing] Auftrag %s: %s (%s)", order["id"], exc.kind, attempts)
        return status
    await _mark_invoiced(db, order, state)
    if order.get("onsite"):
        # Vor Ort bezahlt und vor dem Beleg abgemeldet (#2869): jetzt gibt es den Beleg - die Finanzverwaltung bekommt den Fall
        # zum Erstatten, wie bei einer Abmeldung nach der Rechnung (``billing_orders.cancel_orders_for``).
        fresh = await db.billing_orders.find_one({"id": order["id"]}, {"_id": 0}) or order
        if fresh.get("booking_state") == "cancelled":
            from services import billing_cases

            await billing_cases.open_case(db, fresh, "cancelled_after_invoice", {
                "reason": fresh.get("cancel_reason") or "", "invoice_ref": fresh.get("invoice_ref") or "", "paid_cents": paid_cents(fresh),
                "invoice_status": fresh.get("invoice_status")})
            return "invoiced"
    # Vor Ort (#2869): die Quittung per Mail nur, wenn die Person sie wollte.
    if (order.get("onsite") or {}).get("send_receipt") is not False:
        await _notice(db, order["id"], None, state)
    return "invoiced"


RESYNC_SETTLED_HOURS = 24


def _due_query(full: bool) -> dict:
    """Welche Belege der Abgleich jetzt liest: unbezahlte immer; bezahlte, gutgeschriebene und
    aufgegebene einmal am Tag (eine spätere Gutschrift oder Löschung darf nicht unbemerkt bleiben)."""
    if full:
        return {"status": "invoiced"}
    stale = (now_utc() - timedelta(hours=RESYNC_SETTLED_HOURS)).isoformat()
    return {"status": "invoiced", "$or": [
        {"payment_state": {"$nin": list(SETTLED_STATES)}},
        {"synced_at": {"$lt": stale}},
        {"synced_at": {"$exists": False}},
        # Nach einer Rückkehr gleich neu lesen (#2250), auch einen bezahlten Beleg: Der Prüffall dazu wartet auf Dolibarr.
        {"resync_due_at": {"$exists": True}},
    ]}


async def _review_cases(db, order: dict, state: dict, payments: list[dict] | None) -> int:
    """Was Dolibarr sagt, mit dem Auftrag vergleichen - Abweichungen werden Prüffälle, aufgelöste
    Fälle schließen sich von selbst. Nichts wird zurückgeschrieben."""
    from services import billing_cases

    opened = 0
    total = int(order.get("total_cents") or 0)
    credited = sum(note["total_cents"] for note in state.get("credit_notes") or [] if note["status"] != "draft")
    # Betrag: der Beleg muss auf den eingefrorenen Preis lauten - eine Gutschrift dazu ist in Ordnung.
    if state.get("remote_total_cents") is not None and state["remote_total_cents"] != total and state["invoice_type"] == 0:
        opened += 1
        await billing_cases.open_case(db, order, "amount_mismatch", {"invoiced_cents": total, "remote_cents": state["remote_total_cents"], "invoice_ref": state["invoice_ref"]})
    else:
        await billing_cases.auto_resolve(db, order["id"], "amount_mismatch", "Der Betrag in Dolibarr stimmt wieder mit dem Auftrag überein.")
    if order.get("thirdparty_id") and state.get("remote_socid") and int(order["thirdparty_id"]) != int(state["remote_socid"]):
        opened += 1
        await billing_cases.open_case(db, order, "recipient_mismatch", {"expected": int(order["thirdparty_id"]), "remote": int(state["remote_socid"]), "invoice_ref": state["invoice_ref"]})
    else:
        await billing_cases.auto_resolve(db, order["id"], "recipient_mismatch", "Der Beleg hängt wieder am erwarteten Geschäftspartner.")
    if state.get("payment_state") == "overpaid":
        opened += 1
        await billing_cases.open_case(db, order, "overpaid", {"over_cents": -int(state.get("remaining_cents") or 0), "invoice_ref": state["invoice_ref"]})
    else:
        await billing_cases.auto_resolve(db, order["id"], "overpaid", "Die Überzahlung ist in Dolibarr ausgeglichen.")
    # Der Stand der Buchung frisch gelesen: Kommt die Person während des Abgleichs zurück (#2184), ist eine Zahlung keine auf eine stornierte Buchung.
    booking = await db.billing_orders.find_one({"id": order["id"]}, {"_id": 0, "booking_state": 1, "paid_cents_at_cancel": 1, "booking_events": 1,
                                                                      "credit_note_id": 1, "credit_note_ref": 1, "credit_note_source": 1}) or {}
    paid_now = paid_cents({**order, **{k: v for k, v in state.items() if k != "remote_socid"}}, payments)
    if booking.get("booking_state") != "cancelled":
        opened += await _review_rebooked(db, order, state, booking, paid_now)
    else:
        at_cancel = int(booking.get("paid_cents_at_cancel") or 0)
        # Ausgeglichen (#2664): Gutschriften im Status bezahlt - in ein Guthaben umgewandelt oder erstattet - decken das Geld nach dem Storno.
        # Ein Entwurf oder eine nur freigegebene Gutschrift gleicht nichts aus.
        settled_notes = [note for note in state.get("credit_notes") or [] if note["status"] == "paid"]
        if paid_now > at_cancel and settled_notes and sum(note["total_cents"] for note in settled_notes) >= paid_now - at_cancel:
            refs = ", ".join(note["ref"] for note in settled_notes if note["ref"]) or "ohne Nummer"
            await billing_cases.auto_resolve(db, order["id"], "paid_after_cancel", f"In Dolibarr ausgeglichen (Gutschrift {refs}).", detail={"paid_cents": paid_now})
        # Erledigt ist erledigt (#2664): Für Geld, das ein erledigter Fall schon kannte, kommt kein neuer - erst für weiteres.
        elif paid_now > max(at_cancel, await billing_cases.settled_paid_cents(db, order["id"])):
            opened += 1
            await billing_cases.open_case(db, order, "paid_after_cancel", {"paid_cents": paid_now, "invoice_ref": state["invoice_ref"]})
        # Dolibarr hat den Storno aufgelöst: Gutschrift über den ganzen Betrag oder Beleg aufgegeben.
        if state.get("invoice_status") == "abandoned":
            await billing_cases.auto_resolve(db, order["id"], "cancelled_after_invoice", "Der Beleg ist in Dolibarr aufgegeben.")
        elif credited and credited >= total:
            refs = ", ".join(note["ref"] for note in state.get("credit_notes") or [] if note["status"] != "draft") or "Gutschrift"
            await billing_cases.auto_resolve(db, order["id"], "cancelled_after_invoice", f"In Dolibarr gutgeschrieben ({refs}).")
    await billing_cases.auto_resolve(db, order["id"], "invoice_gone", "Der Beleg ist in Dolibarr wieder lesbar.")
    return opened


def _same_price(detail: dict, total: int) -> bool:
    """Nennt der Fall der Rückkehr denselben Preis wie der Beleg? Ein wieder geöffneter Fall (nach einer Gutschrift) nennt keinen."""
    return int(detail.get("new_total_cents", total)) == int(detail.get("invoiced_cents", total))


def _credited_after(notes: list[dict], restored_at: str, *, undated_counts: bool) -> bool:
    """Gibt es eine Gutschrift (kein Entwurf) von nach der Rückkehr (#2250)? Mit Datum zählt es; ohne Datum nur, wenn es schon einen
    Fall der Rückkehr gibt - so öffnet eine ältere Gutschrift an Altdaten keinen neuen. Dolibarr kennt nur ganze Sekunden: Eine
    Gutschrift aus derselben Sekunde wie die Rückkehr zählt nicht als danach."""
    try:
        back = datetime.fromisoformat(restored_at).replace(microsecond=0)
    except ValueError:
        return False
    return any(note["status"] != "draft" and (datetime.fromisoformat(note["at"]) > back if note.get("at") else undated_counts) for note in notes)


async def _review_rebooked(db, order: dict, state: dict, booking: dict, paid_now: int) -> int:
    """Wieder angemeldet, obwohl der Beleg existiert (#2250): Was Dolibarr sagt, entscheidet über den Fall „Wieder angemeldet, Beleg
    gilt weiter“. Nichts wird nach Dolibarr geschrieben.

    - Der Gutschrift-Entwurf der Website ist in Dolibarr gelöscht: „Gutschrift-Entwurf trotz Rückkehr“ ist erledigt.
    - Der Beleg gilt unverändert (keine Gutschrift, auch kein Entwurf, Betrag wie eingefroren, nicht aufgegeben): Die Person ist wieder
      dabei, es gibt nichts gutzuschreiben und nichts zu erstatten - „Storniert, Beleg existiert“ und „Zahlung auf stornierte Buchung“
      sind erledigt, auch bei anderem Preis. Ist der Preis derselbe, auch der Fall der Rückkehr; sonst entscheidet die Finanzverwaltung.
    - Nach der Rückkehr wurde gutgeschrieben: Buchung und Beleg laufen auseinander, der Fall öffnet sich wieder. Erledigt ist
      erledigt (#2664): Für Gutschriften, die ein erledigter Fall schon kannte (``detail.credited_cents``), kommt kein neuer."""
    from services import billing_cases
    from services.billing_cases import REBOOKED_CASE

    events = booking.get("booking_events") or []
    if not events or events[-1].get("state") != "restored":
        return 0
    notes = state.get("credit_notes") or []
    if booking.get("credit_note_id") and booking.get("credit_note_source") == "website" \
            and not any(int(note.get("id") or 0) == int(booking["credit_note_id"]) for note in notes):
        draft = " ".join(filter(None, ["Der Gutschrift-Entwurf", booking.get("credit_note_ref")]))
        await billing_cases.auto_resolve(db, order["id"], "credit_after_return", f"{draft} ist in Dolibarr gelöscht.")
    total = int(order.get("total_cents") or 0)
    credited = sum(note["total_cents"] for note in notes if note["status"] != "draft")
    ref = state.get("invoice_ref") or order.get("invoice_ref") or ""
    unchanged = not credited and not notes and state.get("invoice_status") != "abandoned" and state.get("remote_total_cents") in (None, total)
    # Frisch gelesen, direkt vor dem Schließen: Ist die Buchung inzwischen wieder storniert, gelten die Storno-Fälle wieder.
    if unchanged and await db.billing_orders.find_one({"id": order["id"], "booking_state": {"$ne": "cancelled"}}, {"_id": 0, "id": 1}):
        await billing_cases.auto_resolve(db, order["id"], "cancelled_after_invoice",
                                         f"Die Person ist wieder angemeldet, der Beleg {ref} gilt in Dolibarr unverändert weiter – keine Gutschrift.")
        await billing_cases.auto_resolve(db, order["id"], "paid_after_cancel", "Person wieder angemeldet – die Zahlung gilt für den Beleg.",
                                         detail={"paid_cents": paid_now})
    case = await db.billing_cases.find_one({"order_id": order["id"], "kind": REBOOKED_CASE, "status": "open"}, {"_id": 0, "detail": 1})
    if case:
        detail = case.get("detail") or {}
        if unchanged and _same_price(detail, total):
            await billing_cases.auto_resolve(db, order["id"], REBOOKED_CASE, f"Der Beleg {ref} gilt in Dolibarr unverändert weiter – keine Gutschrift.",
                                             detail={"credited_cents": 0})
        elif credited != int(detail.get("credited_cents") or 0):
            # Der offene Fall trägt, was er zuletzt gesehen hat - von Hand erledigt, gilt das als erledigt.
            await billing_cases.open_case(db, order, REBOOKED_CASE, {"credited_cents": credited})
        return 0
    known = await db.billing_cases.find_one({"order_id": order["id"], "kind": REBOOKED_CASE}, {"_id": 0, "id": 1}) is not None
    if _credited_after(notes, str(events[-1].get("at") or ""), undated_counts=known) \
            and credited > await billing_cases.settled_paid_cents(db, order["id"], REBOOKED_CASE, "credited_cents"):
        # Der Betrag steht in ``credited_cents`` (die Finanzseite zeigt ihn) - im Grund veraltete er mit der nächsten Gutschrift.
        await billing_cases.open_case(db, order, REBOOKED_CASE, {"reason": "Nach der Rückkehr in Dolibarr gutgeschrieben", "credited_cents": credited, "invoice_ref": ref})
        return 1
    return 0


# Was am Auftrag zum Beleg gehört: Ist der Entwurf in Dolibarr gelöscht, gibt es das alles nicht mehr (#2226).
INVOICE_FIELDS = ("invoice_id", "invoice_ref", "invoice_status", "invoice_type", "paid", "paid_at", "remaining", "total", "remote_total_cents", "remaining_cents",
                  "due_on", "credit_notes", "payment_state", "payments", "close_code", "close_note", "invoiced_at", "synced_at",
                  "sync_error", "sync_error_text", "sync_error_at", "pdf_built_at", "pdf_source", "pdf_missing", "pdf_error", "pdf_error_text", "pdf_error_at", "pdf_attempts",
                  "invoice_notice_due_at", "credit_note_due_at", "credit_note_claim_at", "credit_note_returned_at", "resync_due_at")
# Prüffälle, die am Beleg hängen - mit dem gelöschten Entwurf sind sie gegenstandslos. „Buchung nach dem Beleg geändert“ bleibt:
# Der eingefrorene Preis passt dann nicht mehr, das entscheidet die Finanzverwaltung.
DRAFT_CASES = ("invoice_gone", "amount_mismatch", "recipient_mismatch", "cancelled_after_invoice")


async def _draft_is_gone(client: DolibarrClient, order: dict, exc: DolibarrError) -> bool:
    """Beweist dieses „nicht gefunden“, dass der Entwurf weg ist? Nur bei einem Entwurf, nur wenn Dolibarr selbst geantwortet hat
    (eine Fehlerangabe im Text - die Seite „Not Found“ eines Webservers davor ist kein Beweis), und nur wenn Dolibarr auch über
    die Auftragskennung nichts findet. Scheitert dieser zweite Blick, kommt sein Fehler nach oben: Dann ist nichts bewiesen."""
    if exc.kind != "not_found" or exc.detail is None or order.get("invoice_status") != "draft":
        return False
    return not await client.invoices_by_ref_ext(ref_ext_for(order))


async def _remove_draft(db, order: dict) -> bool:
    """Der Entwurf ist in Dolibarr gelöscht: Der Beleg gilt als entfernt. Offene Prüffälle dazu sind erledigt, die Anmeldung steht
    wieder ohne Beleg da. Neu abgerechnet wird nicht von selbst - sonst käme ein gelöschter Entwurf immer wieder: Der Auftrag wartet auf
    die Freigabe der Finanzverwaltung (und findet über ``ref_ext`` einen Beleg, den Dolibarr doch noch hat). Bei stornierter Buchung ist er zu Ende."""
    from services import billing_cases

    now = now_utc().isoformat()
    # Frisch gelesen und im Filter festgehalten: Kommt die Person gerade zurück (#2184), endet der Auftrag nicht mit dem Storno.
    fresh = await db.billing_orders.find_one({"id": order["id"]}, {"_id": 0, "booking_state": 1, "booking_changed_at": 1}) or {}
    cancelled = fresh.get("booking_state") == "cancelled"
    ref = str(order.get("invoice_ref") or order.get("invoice_id"))
    note = "" if cancelled else f"Entwurf {ref} wurde in Dolibarr gelöscht. Soll neu abgerechnet werden: „Freigeben“. Sonst: „Keine neue Rechnung“."
    # Wieder angemeldet zum selben Preis (#2250): Mit dem Entwurf ist auch dieser Fall gegenstandslos. Nennt er einen anderen Preis
    # oder hat sich die Buchung sonst geändert, bleibt er offen - dann „Preis prüfen“.
    rebooked = await db.billing_cases.find_one({"order_id": order["id"], "kind": billing_cases.REBOOKED_CASE, "status": "open"}, {"_id": 0, "detail": 1})
    rebooked_settles = bool(rebooked) and _same_price(rebooked.get("detail") or {}, int(order.get("total_cents") or 0))
    changed = await db.billing_cases.find_one({"order_id": order["id"], "kind": "changed_after_invoice", "status": "open"}, {"_id": 0, "id": 1})
    if fresh.get("booking_changed_at") and not cancelled and (changed or not rebooked_settles):
        note += " Die Buchung wurde nach dem Beleg geändert – Preis prüfen."
    done = await db.billing_orders.update_one(
        {"id": order["id"], "status": "invoiced", "invoice_id": order["invoice_id"], "booking_state": "cancelled" if cancelled else {"$ne": "cancelled"}},
        {"$set": {"status": "cancelled" if cancelled else "held", "note": note, "attempts": 0, "updated_at": now},
         "$unset": {field: "" for field in INVOICE_FIELDS},
         "$push": {"removed_invoices": {"invoice_id": order["invoice_id"], "invoice_ref": ref, "at": now}}})
    if done.modified_count != 1:
        return False
    collection = {"event": db.event_registrations, "tournament": db.tournament_registrations}.get(order.get("kind"))
    if collection is not None:
        # Nur die Anmeldung, die genau diesen Beleg trägt (#2184) - eine Neuanmeldung dazwischen hat ihren eigenen Auftrag.
        await collection.update_one({**own_registration(order), "invoice_id": order["invoice_id"]}, {"$set": {"billing_status": "cancelled" if cancelled else "pending"},
                                                                       "$unset": {"invoice_id": "", "invoice_ref": "", "invoice_status": "", "payment_state": ""}})
    for kind in DRAFT_CASES + ((billing_cases.REBOOKED_CASE,) if rebooked_settles and not cancelled else ()):
        await billing_cases.auto_resolve(db, order["id"], kind, f"Der Entwurf {ref} ist in Dolibarr gelöscht.")
    await db.audit_logs.insert_one({"id": new_id(), "action": "billing.invoice.removed", "target_id": order["id"], "actor_id": None,
                                    "data": {"registration_id": order.get("registration_id"), "invoice_id": order["invoice_id"], "invoice_ref": ref}, "created_at": now})
    logger.info("[billing] Entwurf %s zu Auftrag %s ist in Dolibarr gelöscht", ref, order["id"])
    return True


async def sync_one(db, settings: dict, client: DolibarrClient, order: dict, counts: dict | None = None) -> dict | None:
    """Einen Beleg samt Zahlungen und Gutschriften nachlesen. Nicht lesbar → sichtbar am Auftrag
    (`sync_error`), nie still; freigegebener Beleg verschwunden → Prüffall; gelöschter Entwurf → entfernt
    (#2226). Gibt den Stand zurück, None ohne."""
    from services import billing_cases

    counts = counts if counts is not None else {"looked": 0, "changed": 0, "paid": 0, "cases": 0, "errors": 0}
    counts["looked"] += 1
    now = now_utc().isoformat()
    # Welcher Schritt scheitert: Nur „nicht gefunden“ beim Beleg selbst heißt, er ist weg - bei den Gutschriften ist es ein Lesefehler.
    step = "invoice"
    try:
        invoice = await client.invoice(int(order["invoice_id"]))
        step = "credit_notes"
        notes = await client.credit_notes_of(int(order["invoice_id"]))
        try:
            payments: list[dict] | None = [payment_view(row) for row in await client.invoice_payments(int(order["invoice_id"]))]
        except DolibarrError as exc:
            if exc.kind not in ("forbidden", "unauthorized"):
                raise
            payments = None   # Zahlungen darf der Website-Benutzer nicht lesen: dann gilt Summe minus Rest.
    except DolibarrError as exc:
        try:
            if step == "invoice" and await _draft_is_gone(client, order, exc):
                if await _remove_draft(db, order):
                    counts["removed"] = counts.get("removed", 0) + 1
                    counts["changed"] += 1
                return None
        except DolibarrError as second:
            exc = second
        counts["errors"] += 1
        await db.billing_orders.update_one({"id": order["id"]}, {"$set": {"sync_error": exc.kind, "sync_error_text": exc.text, "sync_error_at": now}})
        if exc.kind == "not_found" and step == "invoice":
            counts["cases"] += 1
            await billing_cases.open_case(db, order, "invoice_gone", {"invoice_ref": order.get("invoice_ref") or "", "invoice_id": order.get("invoice_id")})
        else:
            logger.warning("[billing] Stand von Beleg %s nicht lesbar: %s", order.get("invoice_id"), exc.kind)
        return None
    state = _invoice_state(invoice, credit_notes=notes)
    if order.get("anonymized_at"):
        state.pop("close_note", None)   # Kontolöschung: die Anmerkung bleibt in Dolibarr beim Beleg, hierher kommt sie nicht mehr.
    changed = any(state.get(key) != order.get(key) for key in ("invoice_status", "paid", "invoice_ref", "payment_state", "remaining_cents", "remote_total_cents")) \
        or any(key in state and state[key] != (order.get(key) or "") for key in ("close_code", "close_note")) \
        or (payments is not None and payments != (order.get("payments") or [])) or state["credit_notes"] != (order.get("credit_notes") or [])
    await _mark_invoiced(db, order, state, payments=payments, read_at=now)
    # Fehlende PDFs nachbauen (#840) - auch für Belege, die jemand in Dolibarr von Hand freigegeben hat.
    if await ensure_pdf(db, settings, client, order, invoice) == "built":
        counts["pdfs"] = counts.get("pdfs", 0) + 1
    # Freigegeben, seit wir zuletzt nachgesehen haben (auch von Hand in Dolibarr)? Dann die Meldung (#841).
    if await _notice(db, order["id"], order.get("invoice_status"), state):
        counts["notices"] = counts.get("notices", 0) + 1
    if changed:
        counts["changed"] += 1
        if state["paid"] and not order.get("paid"):
            counts["paid"] += 1
    counts["cases"] += await _review_cases(db, order, state, payments)
    return state


async def sync_invoiced(db, settings: dict, client: DolibarrClient, limit: int = 50, *, full: bool = False, order_ids: list[str] | None = None) -> dict:
    """Belege nachlesen: freigegeben? bezahlt? teilweise? gutgeschrieben? Dolibarr ist dafür führend."""
    counts = {"looked": 0, "changed": 0, "paid": 0, "cases": 0, "errors": 0}
    query = {"status": "invoiced", "id": {"$in": list(order_ids)}} if order_ids is not None else _due_query(full)
    rows = await db.billing_orders.find(query, {"_id": 0}).sort("synced_at", 1).to_list(limit)
    for order in rows:
        await sync_one(db, settings, client, order, counts)
    return counts


# ---------------------------------------------------------------- Gutschrift-Entwurf bei Abmeldung (#843)

CREDIT_SETTING = "credit_note_draft_on_cancel"
CREDIT_MAX_ATTEMPTS = 3


def credit_ref_ext(order: dict) -> str:
    """Die Kennung des Gutschrift-Entwurfs - findet ihn nach einem Abbruch wieder, statt einen zweiten anzulegen."""
    return f"credit-{ref_ext_for(order)}"


def credit_note_payload(invoice: dict, *, ref_ext: str, note: str) -> dict:
    """Ein Gutschrift-Entwurf zum Beleg: Art 2 mit Bezug (`fk_facture_source`), dieselben Zeilen mit negativem Preis -
    so speichert Dolibarr Gutschriften. Ohne lesbare Zeilen keiner (der Kassier legt ihn dann von Hand an)."""
    lines = []
    for line in invoice.get("lines") or []:
        try:
            price = abs(float(line.get("subprice") or 0))
            qty = max(1, int(float(line.get("qty") or 1)))
            rate = float(line.get("tva_tx") or 0)
        except (TypeError, ValueError):
            continue
        if price == 0:
            continue
        entry = {"desc": str(line.get("desc") or line.get("description") or line.get("label") or "Gutschrift")[:MAX_DESC],
                 "subprice": -price, "qty": qty, "tva_tx": rate, "product_type": int(line.get("product_type") or 1)}
        if line.get("fk_product"):
            entry["fk_product"] = int(line["fk_product"])
        lines.append(entry)
    if not lines:
        raise DolibarrError("bad_request", 400, {"message": "Der Beleg hat keine lesbaren Zeilen."})
    return {"socid": int(invoice.get("socid") or 0), "type": 2, "fk_facture_source": int(invoice["id"]), "date": int(time.time()),
            "ref_ext": ref_ext, "note_public": note[:MAX_EXTRA_TEXT], "lines": lines}


async def _credit_case(db, order: dict, text: str, ref: str = "") -> None:
    from services import billing_cases

    await billing_cases.open_case(db, order, "cancelled_after_invoice", {"credit_note": text, **({"credit_note_ref": ref} if ref else {})})


async def credit_after_return_case(db, order: dict, ref: str, returned_at: str) -> None:
    """Der Gutschrift-Entwurf der Website liegt in Dolibarr, aber die Person ist zurück (#2184): Die Finanzverwaltung löscht ihn."""
    from services import billing_cases

    await billing_cases.open_case(db, order, "credit_after_return", {
        "credit_note_ref": ref, "returned_at": returned_at,
        "credit_note": f"Gutschrift-Entwurf {ref} liegt in Dolibarr, die Person ist aber wieder angemeldet – in Dolibarr löschen."})
    await _settle_contradicting_cancel_case(db, order["id"])


async def _settle_contradicting_cancel_case(db, order_id: str) -> None:
    """„Storniert, Beleg existiert“ sagt „Entwurf freigeben“, „Gutschrift-Entwurf trotz Rückkehr“ sagt „löschen“ (#2184): Ist der
    zweite offen, ist der erste erledigt - die Person ist zurück."""
    from services import billing_cases

    if await db.billing_cases.find_one({"order_id": order_id, "kind": "credit_after_return", "status": "open"}, {"_id": 0, "id": 1}):
        await billing_cases.auto_resolve(db, order_id, "cancelled_after_invoice",
                                         "Die Person ist wieder angemeldet – den Gutschrift-Entwurf nicht freigeben, sondern löschen (Fall „Gutschrift-Entwurf trotz Rückkehr“).")


async def draft_credit_note(db, settings: dict, client: DolibarrClient, order: dict) -> str:
    """Den vorgemerkten Gutschrift-Entwurf anlegen: „created“, „linked“ (in Dolibarr gibt es schon eine Gutschrift),
    „draft_invoice“ (der Beleg ist noch Entwurf - löschen statt gutschreiben), „skipped“ oder „failed“."""
    now = now_utc().isoformat()
    # Der Merker vor allem anderen: ein zweiter Lauf zur selben Zeit legt nichts doppelt an. Nur solange die Buchung storniert ist -
    # ist die Person zurück (#2184), gibt es nichts gutzuschreiben, auch wenn die Vormerkung noch steht.
    claimed = await db.billing_orders.update_one(
        {"id": order["id"], "booking_state": "cancelled", "credit_note_due_at": {"$exists": True}, "credit_note_id": {"$exists": False},
         "credit_note_claim_at": {"$exists": False}},
        {"$set": {"credit_note_claim_at": now}},
    )
    if claimed.modified_count != 1:
        return "skipped"

    async def finish(fields: dict) -> None:
        await db.billing_orders.update_one({"id": order["id"]}, {"$set": {**fields, "updated_at": now_utc().isoformat()},
                                                                 "$unset": {"credit_note_due_at": "", "credit_note_claim_at": "", "credit_note_error": "",
                                                                            "credit_note_returned_at": ""}})

    try:
        invoice = await client.invoice(int(order["invoice_id"]))
        state = _invoice_state(invoice)
        if state["invoice_status"] == "draft":
            await finish({"credit_note_note": "draft_invoice"})
            await _credit_case(db, order, "Der Beleg ist noch Entwurf – in Dolibarr löschen, eine Gutschrift braucht es nicht.")
            return "draft_invoice"
        if state["invoice_status"] == "abandoned":
            await finish({"credit_note_note": "abandoned"})
            return "skipped"
        existing = await client.credit_notes_of(int(order["invoice_id"])) or await client.invoices_by_ref_ext(credit_ref_ext(order))
        if existing:
            found = existing[0]
            ref = str(found.get("ref") or "")
            await finish({"credit_note_id": int(found["id"]), "credit_note_ref": ref, "credit_note_source": "dolibarr"})
            await _credit_case(db, order, f"In Dolibarr gibt es schon eine Gutschrift ({ref}) – keine zweite angelegt.", ref)
            return "linked"
        # Während Dolibarr gefragt wurde, kann die Person zurückgekommen sein (#2184): dann keine Gutschrift.
        if not await db.billing_orders.find_one({"id": order["id"], "booking_state": "cancelled"}, {"_id": 0, "id": 1}):
            await finish({"credit_note_note": "booking_restored"})
            return "skipped"
        note = f"Gutschrift zu {state['invoice_ref']} – Abmeldung" + (f": {order['cancel_reason']}" if order.get("cancel_reason") else "")
        credit_id = await client.create_invoice(credit_note_payload(invoice, ref_ext=credit_ref_ext(order), note=note))
        try:
            ref = str((await client.invoice(credit_id)).get("ref") or "")
        except DolibarrError:
            ref = ""
        ref = ref or f"(PROV{credit_id})"
        # Das letzte Fenster (#2184): Kam die Person zurück, während Dolibarr den Entwurf anlegte, bleibt er vermerkt - die
        # Finanzverwaltung löscht ihn. Erst den Entwurf an den Auftrag schreiben, dann den Stand frisch lesen: Kommt die Rückkehr
        # davor, sieht der Lauf sie (Stand und Merker ``credit_note_returned_at``); kommt sie danach, sieht die Rückbuchung den
        # Entwurf und öffnet den Fall selbst (``billing_orders.rebook_after_invoice``).
        await db.billing_orders.update_one({"id": order["id"]}, {"$set": {"credit_note_id": credit_id, "credit_note_ref": ref, "credit_note_source": "website",
                                                                          "credit_note_created_at": now, "updated_at": now_utc().isoformat()},
                                                                 "$unset": {"credit_note_due_at": "", "credit_note_claim_at": "", "credit_note_error": ""}})
        after = await db.billing_orders.find_one({"id": order["id"]}, {"_id": 0, "booking_state": 1, "credit_note_returned_at": 1}) or {}
        await db.billing_orders.update_one({"id": order["id"]}, {"$unset": {"credit_note_returned_at": ""}})
        if after.get("booking_state") != "cancelled":
            await credit_after_return_case(db, order, ref, after.get("credit_note_returned_at") or now)
            return "created"
        await _credit_case(db, order, f"Gutschrift-Entwurf {ref} über den ganzen Betrag liegt in Dolibarr bereit – prüfen (Teilbetrag?) und freigeben.", ref)
        # Kam die Rückkehr gerade zwischen Lesen und hier, ist „Gutschrift-Entwurf trotz Rückkehr“ schon offen - dann gilt der Storno-Fall nicht.
        await _settle_contradicting_cancel_case(db, order["id"])
        logger.info("[billing] Gutschrift-Entwurf %s zu Beleg %s", ref, state["invoice_ref"])
        return "created"
    except DolibarrError as exc:
        attempts = int(order.get("credit_note_attempts") or 0) + 1
        update: dict = {"$set": {"credit_note_error": exc.text, "credit_note_attempts": attempts},
                        "$unset": {"credit_note_claim_at": "", "credit_note_returned_at": ""}}
        if attempts >= CREDIT_MAX_ATTEMPTS:
            update["$unset"]["credit_note_due_at"] = ""
        await db.billing_orders.update_one({"id": order["id"]}, update)
        message = (exc.detail or {}).get("message") or exc.text
        await _credit_case(db, order, f"Gutschrift-Entwurf nicht angelegt: {message}" + ("" if attempts < CREDIT_MAX_ATTEMPTS else " – bitte von Hand in Dolibarr anlegen."))
        logger.warning("[billing] Gutschrift-Entwurf zu Auftrag %s gescheitert: %s (%s)", order["id"], exc.kind, attempts)
        return "failed"


async def draft_credit_notes_due(db, settings: dict, client: DolibarrClient, limit: int = 20) -> int:
    """Vorgemerkte Gutschrift-Entwürfe anlegen - nur mit Schalter und Schreibzugriff. Gibt die Zahl der neuen zurück."""
    if not settings.get(CREDIT_SETTING) or not write_capable(settings):
        return 0
    rows = await db.billing_orders.find({"status": "invoiced", "booking_state": "cancelled", "credit_note_due_at": {"$exists": True},
                                         "credit_note_id": {"$exists": False}}, {"_id": 0}).sort("credit_note_due_at", 1).to_list(limit)
    created = 0
    for order in rows:
        if await draft_credit_note(db, settings, client, order) == "created":
            created += 1
    return created
