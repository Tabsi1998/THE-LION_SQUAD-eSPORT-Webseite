"""Vereins-T-Shirt beim Erstbeitritt (#2963): bezahlt mit der ersten Beitragsrechnung, bestellt über den Shop.

Das Vereinsmodul setzt im Eintrittsjahr eine eigene Zeile „Vereins-T-Shirt“ auf die erste Beitragsrechnung (Vereine
#292, ``oneoff`` an der Mitgliedsart). Die Website fragt im Antrag die Größe ab und legt, sobald diese Rechnung bezahlt
ist, **genau eine** Shop-Bestellung an - ohne zweite Rechnung über den Shop (``order_source = "club"``, siehe
``shop_orders.UNBILLED_SOURCES``).

Ablauf und Regeln:

- **Eintrag** (``club_shirts``, einer je Konto und je Mitglied - eindeutige Indizes): entsteht mit dem Antrag, wenn die
  Mitgliedsart einen Zusatz hat und der Schalter an ist. Stände: ``waiting_payment`` → ``ordered``; ohne Größe
  ``waiting_size``; ``stopped`` von Hand oder nach einer Rückzahlung.
- **Erkennen** (``sweep``, Job alle 10 Minuten): die Rechnungen des Mitglieds aus Dolibarr. Ausgelöst wird nur, wenn die
  **früheste Beitragsrechnung** des Mitglieds am oder nach dem Antragstag ausgestellt und **voll bezahlt** ist. Nur auf
  der ersten Beitragsrechnung steht der Zusatz - ein Wiedereintritt mit älteren Rechnungen löst nichts aus.
- **Genau einmal:** ``ordered`` wird mit einem kurzen Anspruch (``claim``) atomar erreicht; die Bestellung hat einen
  festen Schlüssel (``club-shirt-<eintrag>``). Zwei Läufe zugleich, ein wiederholter Webhook oder ein Neustart zwischen
  Anlegen und Vermerken ergeben dieselbe eine Bestellung.
- **Schalter aus:** bezahlte Einträge werden nur vermerkt (``paid_while_off``) und beim Einschalten **nicht**
  rückwirkend bestellt - Finanzen lösen sie einzeln aus („Jetzt bestellen“).
- **Rückzahlung** (erste Beitragsrechnung aufgegeben oder eine Gutschrift zu einer Beitragsrechnung): vorher gestoppt;
  nachher storniert, solange die Bestellung noch nicht bei Printful liegt, sonst nur ein Hinweis.
- **Austritt:** bezahlt ist bezahlt - nur ein Hinweis, kein automatischer Stopp.

An Printful geht die Bestellung über die allgemeine Freigabe bezahlter Bestellungen (#1718), nie an ihr vorbei.
Im Protokoll steht nie eine Anschrift; die Anschrift lebt nur an der Bestellung (Lieferanschrift aus dem Antrag).
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from models import new_id, now_utc
from services import shop_catalog, shop_common, shop_order_status, shop_orders
from services.log_safe import log_safe
from services.shop_common import ShopConflict, ShopError

logger = logging.getLogger("tls.shop.club_shirts")

LOCAL_TZ = ZoneInfo("Europe/Vienna")
SETTINGS_ID = "club_shirt"
ACTOR = "system:club-shirt"
WAITING_PAYMENT, WAITING_SIZE, ORDERED, STOPPED = "waiting_payment", "waiting_size", "ordered", "stopped"
STATUS_LABELS = {WAITING_PAYMENT: "wartet auf die erste Beitragszahlung", WAITING_SIZE: "bezahlt, Größe fehlt",
                 ORDERED: "bestellt", STOPPED: "gestoppt"}
OPEN = (WAITING_PAYMENT, WAITING_SIZE)
CLAIM_SECONDS = 300
BATCH = 50
# Bestellte Einträge (Rückzahlung, Austritt) braucht es nicht alle 10 Minuten - höchstens alle 6 Stunden.
ORDERED_RECHECK_HOURS = 6
MAX_INVOICE_PAGES = 10
# Solange die Bestellung noch nicht bei Printful liegt, darf eine Rückzahlung sie stornieren.
BEFORE_PRINTFUL = (shop_order_status.PLACED, shop_order_status.AWAITING_PAYMENT, shop_order_status.PAID,
                   shop_order_status.AWAITING_RELEASE, shop_order_status.PRICE_CHANGED, shop_order_status.FAILED)
SIZE_ORDER = ("XXS", "XS", "S", "M", "L", "XL", "2XL", "XXL", "3XL", "XXXL", "4XL", "5XL")
PAID = "paid"
NOTE_SWITCH_OFF = "switch_off"
NOTE_LEFT = "left"
NOTE_REFUND = "refund"
NOTE_ORDER_FAILED = "order_failed"
NOTE_TEXTS = {
    NOTE_SWITCH_OFF: "Bezahlt, als die Automatik aus war - bei Bedarf von Hand bestellen.",
    NOTE_LEFT: "Mitglied ist ausgetreten - das Shirt ist bezahlt; bei Bedarf stoppen.",
    NOTE_REFUND: "Rückzahlung der ersten Beitragsrechnung - bitte prüfen, die Bestellung liegt schon bei Printful.",
    NOTE_ORDER_FAILED: "Bestellung nicht möglich - Produkt, Größe oder Anschrift prüfen.",
}
LIST_FIELDS = {"_id": 0, "claim": 0}


class ClubShirtError(ShopError):
    """Fachlicher Fehler (Antwort 400/409 an der Route)."""


# ---------------------------------------------------------------- Einstellungen

def normalized(raw: dict | None) -> dict:
    raw = raw or {}
    return {"enabled": raw.get("enabled") is True, "product_id": raw.get("product_id") or None,
            "enabled_at": raw.get("enabled_at"), "updated_at": raw.get("updated_at"), "updated_by": raw.get("updated_by")}


async def load_config(db) -> dict:
    return normalized(await db.settings.find_one({"id": SETTINGS_ID}, {"_id": 0}))


def _size_key(size: str) -> tuple[int, str]:
    upper = size.upper()
    return (SIZE_ORDER.index(upper) if upper in SIZE_ORDER else len(SIZE_ORDER), upper)


async def size_choices(db, config: dict | None = None) -> list[dict]:
    """Die Größen des eingestellten Shirts: je Größe die erste aktive Variante (nach SKU)."""
    config = config if config is not None else await load_config(db)
    if not config.get("product_id"):
        return []
    seen: dict[str, dict] = {}
    for variant in await shop_catalog.variants_of(db, config["product_id"]):
        size = " ".join(str(variant.get("size") or "").split())
        if variant.get("active") is False or variant.get("blocked_reason") or not size or size in seen:
            continue
        seen[size] = {"size": size, "variant_id": variant["id"]}
    return sorted(seen.values(), key=lambda row: _size_key(row["size"]))


async def update_config(db, *, enabled: bool | None, product_id: str | None, actor: dict, reason: Any) -> dict:
    current = await load_config(db)
    after: dict = {}
    if product_id is not None:
        clean = str(product_id).strip() or None
        if clean and not await shop_catalog.get_product(db, clean):
            raise ClubShirtError("Dieses Produkt gibt es nicht.")
        if clean != current["product_id"]:
            after["product_id"] = clean
    if enabled is not None and enabled != current["enabled"]:
        after["enabled"] = enabled
    if not after:
        return current
    product = after.get("product_id", current["product_id"])
    switching_on = after.get("enabled") is True
    if switching_on or (current["enabled"] and "product_id" in after):
        if not product or not await size_choices(db, {"product_id": product}):
            raise ClubShirtError("Erst ein Shirt-Produkt mit mindestens einer aktiven Größe wählen.")
    shop_common.clean_reason(reason, required=switching_on)
    now = now_utc().isoformat()
    if switching_on:
        after["enabled_at"] = now
    await db.settings.update_one({"id": SETTINGS_ID}, {"$set": {"id": SETTINGS_ID, **after, "updated_at": now,
                                                               "updated_by": actor["id"]}}, upsert=True)
    await shop_common.record_admin_action(db, "shop.club_shirt.config", actor_id=actor["id"], target_id=SETTINGS_ID,
                                          reason=reason, data={"before": {k: current.get(k) for k in after},
                                                               "after": after})
    return await load_config(db)


async def form_offer(db, oneoff: dict | None) -> dict | None:
    """Was der Antrag zur Mitgliedsart zeigt: die Größen - nur mit Zusatz, eingeschaltetem Schalter und Produkt."""
    if not oneoff:
        return None
    config = await load_config(db)
    if not config["enabled"]:
        return None
    sizes = await size_choices(db, config)
    return {"sizes": [row["size"] for row in sizes]} if sizes else None


# ---------------------------------------------------------------- Eintrag

def _history(actor_id: str | None, what: str, note: str = "") -> dict:
    return {"at": now_utc().isoformat(), "actor_id": actor_id, "what": what, "note": log_safe(note, 300)}


async def note_application(db, application: dict, *, size: str | None, oneoff: dict | None) -> dict | None:
    """Mit dem Antrag: den Eintrag anlegen (einer je Konto). Ein neuer Antrag vor der Zahlung übernimmt Größe und
    Antrag; nach der Bestellung bleibt alles, wie es ist."""
    offer = await form_offer(db, oneoff)
    if offer is None:
        return None
    clean = clean_size(size, offer["sizes"]) if size else None
    now = now_utc().isoformat()
    fields = {"application_id": application["id"], "size": clean, "oneoff": oneoff, "updated_at": now}
    try:
        await db.club_shirts.update_one(
            {"user_id": application["user_id"]},
            {"$setOnInsert": {"id": new_id(), "user_id": application["user_id"], "status": WAITING_PAYMENT,
                              "created_at": now, "history": [_history(application["user_id"], "noted")]}},
            upsert=True)
    except DuplicateKeyError:
        pass  # gleichzeitig angelegt - der andere Lauf hat denselben Eintrag
    await db.club_shirts.update_one({"user_id": application["user_id"], "status": WAITING_PAYMENT,
                                     "invoice": {"$exists": False}}, {"$set": fields})
    return await db.club_shirts.find_one({"user_id": application["user_id"]}, LIST_FIELDS)


def clean_size(size: Any, sizes: list[str]) -> str:
    text = " ".join(str(size or "").split())
    match = next((choice for choice in sizes if choice.upper() == text.upper()), None)
    if not match:
        raise ClubShirtError("Diese T-Shirt-Größe gibt es nicht - bitte eine aus der Liste wählen.")
    return match


async def own_view(db, user_id: str) -> dict | None:
    row = await db.club_shirts.find_one({"user_id": user_id}, {"_id": 0, "status": 1, "size": 1, "order_id": 1})
    if not row:
        return None
    config = await load_config(db)
    sizes = [choice["size"] for choice in await size_choices(db, config)] if row["status"] in OPEN else []
    return {"status": row["status"], "status_label": STATUS_LABELS[row["status"]], "size": row.get("size"),
            "order_id": row.get("order_id"), "sizes": sizes, "can_set_size": row["status"] in OPEN and bool(sizes)}


async def set_size(db, user_id: str, size: Any, *, actor_id: str) -> dict:
    """Die Größe angeben oder ändern, solange noch nicht bestellt. War schon bezahlt, wird sofort bestellt."""
    row = await db.club_shirts.find_one({"user_id": user_id}, {"_id": 0})
    if not row:
        raise LookupError("Kein Vereins-T-Shirt offen.")
    if row["status"] not in OPEN:
        raise ClubShirtError("Das Vereins-T-Shirt ist schon bestellt oder gestoppt - die Größe ändert jetzt nur der Verein.")
    clean = clean_size(size, [choice["size"] for choice in await size_choices(db)])
    changed = await db.club_shirts.find_one_and_update(
        {"id": row["id"], "status": {"$in": list(OPEN)}},
        {"$set": {"size": clean, "updated_at": now_utc().isoformat()},
         "$push": {"history": _history(actor_id, "size", clean)}},
        return_document=ReturnDocument.AFTER)
    if not changed:
        raise ShopConflict("Das Vereins-T-Shirt wurde inzwischen bestellt.")
    changed.pop("_id", None)
    if changed["status"] == WAITING_SIZE:
        config = await load_config(db)
        if config["enabled"] and not changed.get("paid_while_off"):
            changed = await place(db, changed, actor_id=actor_id, why="Größe nachgetragen")
    return changed


# ---------------------------------------------------------------- Erkennen

def club_day(iso: str | None) -> str | None:
    if not iso:
        return None
    try:
        moment = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment.astimezone(LOCAL_TZ).date().isoformat()


def first_fee_invoice(invoices: list[dict]) -> dict | None:
    """Die früheste Beitragsrechnung (keine Gutschrift) - nur auf ihr steht der Zusatz."""
    fees = [row for row in invoices if row.get("fee") and row.get("type") != "credit_note"]
    return min(fees, key=lambda row: (str(row.get("date") or ""), int(row.get("id") or 0)), default=None)


def judge(invoices: list[dict], applied_on: str | None) -> tuple[str, dict | None]:
    """Was die Rechnungen sagen: ``none`` (noch keine), ``not_first`` (ältere Beitragsrechnung - kein Erstbeitritt),
    ``open``, ``paid`` oder ``refund``."""
    first = first_fee_invoice(invoices)
    if first is None:
        return "none", None
    if applied_on and str(first.get("date") or "") < applied_on:
        return "not_first", first
    credited = any(row.get("type") == "credit_note" and row.get("fee") and str(row.get("date") or "") >= str(first.get("date") or "")
                   for row in invoices)
    if first.get("status") == "abandoned" or credited:
        return "refund", first
    if first.get("status") == PAID and float(first.get("remaining") or 0) <= 0:
        return PAID, first
    return "open", first


def _invoice_ref(invoice: dict) -> dict:
    return {"id": int(invoice.get("id") or 0), "ref": str(invoice.get("ref") or ""), "date": invoice.get("date")}


async def _all_invoices(client, member_id: int) -> list[dict]:
    rows: list[dict] = []
    from services.dolibarr_client import PAGE_LIMIT
    for page in range(MAX_INVOICE_PAGES):
        batch = await client.member_invoices(member_id, page=page)
        rows.extend(batch)
        if len(batch) < PAGE_LIMIT:
            break
    return rows


async def _member(db, settings: dict, user_id: str) -> dict | None:
    from services.dolibarr_links import member_key, verified_link
    link = await verified_link(db, settings, user_id)
    if not link or link.get("member_id") is None:
        return None
    return {"member_id": int(link["member_id"]), "member_key": member_key(settings, int(link["member_id"]))}


async def _note(db, row: dict, note: str | None) -> None:
    if row.get("attention") == note:
        return
    await db.club_shirts.update_one({"id": row["id"]}, {"$set": {"attention": note, "updated_at": now_utc().isoformat()}})
    row["attention"] = note


async def evaluate(db, client, settings: dict, row: dict) -> str:
    """Einen Eintrag mit den Rechnungen abgleichen. Liefert, was geschah."""
    member = await _member(db, settings, row["user_id"])
    if member is None:
        return "unlinked"
    if row.get("member_key") != member["member_key"]:
        try:
            await db.club_shirts.update_one({"id": row["id"]}, {"$set": {"member_key": member["member_key"]}})
        except DuplicateKeyError:
            # Für dieses Mitglied gibt es schon einen Eintrag (anderes Konto) - nie ein zweites Shirt.
            await _stop(db, row, actor_id=ACTOR, reason="Für dieses Mitglied gibt es schon ein Vereins-T-Shirt.")
            return "duplicate_member"
        row["member_key"] = member["member_key"]
    application = await db.membership_applications.find_one({"id": row.get("application_id")},
                                                             {"_id": 0, "created_at": 1})
    verdict, invoice = judge(await _all_invoices(client, member["member_id"]), club_day((application or {}).get("created_at")))
    if row["status"] == ORDERED:
        return await _after_order(db, row, verdict)
    if verdict == "not_first":
        await _stop(db, row, actor_id=ACTOR, reason="Kein Erstbeitritt: es gibt eine ältere Beitragsrechnung.")
        return "not_first"
    if verdict == "refund":
        await _stop(db, row, actor_id=ACTOR, reason="Rückzahlung der ersten Beitragsrechnung.")
        return "refund"
    if verdict != PAID:
        return verdict
    if not row.get("invoice"):
        await db.club_shirts.update_one({"id": row["id"], "invoice": {"$exists": False}},
                                        {"$set": {"invoice": _invoice_ref(invoice), "paid_at": now_utc().isoformat()},
                                         "$push": {"history": _history(ACTOR, "paid", str(invoice.get("ref") or ""))}})
        row["invoice"] = _invoice_ref(invoice)
    config = await load_config(db)
    if row.get("paid_while_off"):
        return "paid_while_off"
    if not config["enabled"]:
        await db.club_shirts.update_one({"id": row["id"]}, {"$set": {"paid_while_off": True}})
        await _note(db, row, NOTE_SWITCH_OFF)
        return "paid_while_off"
    if not row.get("size"):
        await db.club_shirts.update_one({"id": row["id"], "status": WAITING_PAYMENT}, {"$set": {"status": WAITING_SIZE}})
        return "waiting_size"
    placed = await place(db, row, actor_id=ACTOR, why=f"Erste Beitragsrechnung {row['invoice']['ref']} bezahlt")
    return "ordered" if placed.get("status") == ORDERED else "not_ordered"


async def _after_order(db, row: dict, verdict: str) -> str:
    if verdict == "refund":
        order = await shop_orders.get_order(db, row["order_id"]) if row.get("order_id") else None
        if order and order.get("status") in BEFORE_PRINTFUL and not order.get("printful_order_id"):
            await shop_order_status.transition(db, order["id"], shop_order_status.CANCELLED, actor_id=ACTOR,
                                               source="system", reason="Rückzahlung der ersten Beitragsrechnung")
            await _stop(db, row, actor_id=ACTOR, reason="Rückzahlung der ersten Beitragsrechnung - Bestellung storniert.",
                        from_status=ORDERED)
            return "refund_cancelled"
        await _note(db, row, NOTE_REFUND)
        return "refund_noted"
    membership = await db.memberships.find_one({"user_id": row["user_id"]}, {"_id": 0, "member_status": 1})
    if (membership or {}).get("member_status") == "former" and row.get("attention") is None:
        await _note(db, row, NOTE_LEFT)
        return "left_noted"
    return "ordered"


async def sweep(db=None) -> dict:
    """Der Job: offene Einträge und bestellte, deren Bestellung noch nicht bei Printful liegt, abgleichen."""
    from database import get_db
    from services.dolibarr_client import DolibarrClient, DolibarrError, load_settings

    db = db if db is not None else get_db()
    settings = await load_settings(db)
    counts: dict[str, int] = {"looked": 0, "errors": 0}
    if settings.get("mode") != "live":
        return {**counts, "skipped": "dolibarr_off"}
    client = DolibarrClient(settings)
    open_orders = [row["id"] for row in await db.shop_orders.find(
        {"order_source": "club", "status": {"$in": list(BEFORE_PRINTFUL)}}, {"_id": 0, "id": 1}).to_list(BATCH * 4)]
    due = (now_utc() - timedelta(hours=ORDERED_RECHECK_HOURS)).isoformat()
    query = {"$or": [{"status": {"$in": list(OPEN)}},
                     {"status": ORDERED, "order_id": {"$in": open_orders},
                      "$or": [{"checked_at": None}, {"checked_at": {"$lt": due}}]}]}
    # Nach dem letzten Abgleich, nie geprüfte zuerst: jeder Eintrag kommt reihum dran, auch wenn mehr als BATCH
    # Mitglieder (noch) nicht zahlen - sonst verhungert die Warteschlange (QA TAB-610).
    rows = await db.club_shirts.find(query, LIST_FIELDS).sort([("checked_at", 1), ("created_at", 1)]).to_list(BATCH)
    for row in rows:
        counts["looked"] += 1
        try:
            outcome = await evaluate(db, client, settings, row)
            counts[outcome] = counts.get(outcome, 0) + 1
        except DolibarrError as exc:
            if exc.kind != "not_found":
                counts["errors"] += 1
                logger.warning("[club-shirt] Mitgliederverwaltung antwortet nicht (%s)", log_safe(exc.kind))
                break  # Dolibarr antwortet nicht - der nächste Lauf versucht es wieder, dieser Eintrag zuerst
            # Mitglied in Dolibarr gelöscht - als geprüft vermerken und die anderen trotzdem abgleichen
            counts["not_found"] = counts.get("not_found", 0) + 1
        except Exception:  # noqa: BLE001 - ein Eintrag hält die anderen nicht auf
            counts["errors"] += 1
            logger.warning("[club-shirt] Eintrag %s nicht abgeglichen", log_safe(row.get("id")), exc_info=True)
        await db.club_shirts.update_one({"id": row["id"]}, {"$set": {"checked_at": now_utc().isoformat()}})
    return counts


# ---------------------------------------------------------------- Bestellen

def _addresses(person: dict) -> tuple[dict, dict]:
    name = " ".join(f"{person.get('firstname') or ''} {person.get('lastname') or ''}".split())
    lines = {"street": person.get("address"), "zip": person.get("zip"), "city": person.get("town"),
             "country": (person.get("country_code") or "AT").upper()}
    return ({"name": name, **lines, "source": "account"}, {"recipient": name, **lines, "source": "account"})


async def _claim(db, row: dict, allowed: tuple[str, ...]) -> dict | None:
    now = now_utc()
    stale = (now - timedelta(seconds=CLAIM_SECONDS)).isoformat()
    claimed = await db.club_shirts.find_one_and_update(
        {"id": row["id"], "status": {"$in": list(allowed)}, "$or": [{"claim": None}, {"claim.at": {"$lt": stale}}]},
        {"$set": {"claim": {"at": now.isoformat(), "token": new_id()}}}, return_document=ReturnDocument.AFTER)
    if claimed:
        claimed.pop("_id", None)
    return claimed


async def place(db, row: dict, *, actor_id: str, why: str, allowed: tuple[str, ...] = OPEN) -> dict:
    """Die eine Bestellung anlegen. Gewinnt ein anderer Lauf den Anspruch, bleibt es bei seiner Bestellung."""
    claimed = await _claim(db, row, allowed)
    if not claimed:
        return await db.club_shirts.find_one({"id": row["id"]}, LIST_FIELDS) or row
    try:
        order = await _order_for(db, claimed, actor_id=actor_id, why=why)
    except ShopError as exc:
        await db.club_shirts.update_one({"id": claimed["id"]}, {"$set": {"claim": None, "order_error": log_safe(str(exc), 300)}})
        await _note(db, claimed, NOTE_ORDER_FAILED)
        logger.info("[club-shirt] Eintrag %s nicht bestellt: %s", log_safe(claimed["id"]), log_safe(str(exc)))
        return {**claimed, "claim": None, "order_error": str(exc)}
    done = await db.club_shirts.find_one_and_update(
        {"id": claimed["id"], "claim.token": claimed["claim"]["token"]},
        {"$set": {"status": ORDERED, "order_id": order["id"], "ordered_at": now_utc().isoformat(), "claim": None,
                  "attention": None, "order_error": None},
         "$push": {"history": _history(actor_id, "ordered", why)}},
        projection=LIST_FIELDS, return_document=ReturnDocument.AFTER)
    return done or await db.club_shirts.find_one({"id": claimed["id"]}, LIST_FIELDS)


async def _order_for(db, row: dict, *, actor_id: str, why: str) -> dict:
    if not row.get("size"):
        raise ShopError("Die T-Shirt-Größe fehlt.")
    choice = next((c for c in await size_choices(db) if c["size"] == row["size"]), None)
    if not choice:
        raise ShopError("Die gewählte Größe ist beim eingestellten Shirt nicht lieferbar.")
    application = await db.membership_applications.find_one({"id": row.get("application_id")}, {"_id": 0, "person": 1})
    person = (application or {}).get("person")
    if not person:
        raise ShopError("Keine Anschrift aus dem Antrag.")
    billing, shipping = _addresses(person)
    invoice = row.get("invoice") or {}
    order, _created = await shop_orders.place_order(
        db, user_id=row["user_id"], idempotency_key=f"club-shirt-{row['id']}", buyer_kind="member",
        lines=[{"variant_id": choice["variant_id"], "quantity": 1, "gamertag": None}],
        # Kosten trägt der Verein, abgerechnet ist das Shirt mit dem Beitrag - der Versand steht hier nur als 0;
        # die echten Kosten nennt die Prüfung vor der Freigabe (#1718).
        shipping_estimate_cents=0, billing_address=billing, shipping_address=shipping, actor_id=actor_id,
        internal=True, order_source="club",
        covered_by={"kind": "membership_fee", "invoice_ref": invoice.get("ref") or None,
                    "invoice_id": invoice.get("id") or None, "club_shirt_id": row["id"]})
    # Bezahlt ist es über den Beitrag: auf „bezahlt“, damit die Freigabe es kennt - mehrfach aufrufbar.
    reason = log_safe(why, 200)
    for target in (shop_order_status.AWAITING_PAYMENT, shop_order_status.PAID):
        current = await shop_orders.get_order(db, order["id"])
        if current and shop_order_status.allowed(current.get("status"), target):
            await shop_order_status.transition(db, order["id"], target, actor_id=actor_id, source="system",
                                               reason=reason, tolerate_behind=True)
    return order


# ---------------------------------------------------------------- Finanzen

async def _stop(db, row: dict, *, actor_id: str, reason: str, from_status: str | None = None) -> None:
    allowed = [from_status] if from_status else list(OPEN)
    await db.club_shirts.update_one(
        {"id": row["id"], "status": {"$in": allowed}},
        {"$set": {"status": STOPPED, "stop_reason": log_safe(reason, 300), "stopped_by": actor_id,
                  "stopped_at": now_utc().isoformat(), "claim": None},
         "$push": {"history": _history(actor_id, "stopped", reason)}})


async def act(db, shirt_id: str, action: str, *, actor: dict, reason: Any, size: Any = None) -> dict:
    """Aktionen von Finanzen, immer ins Protokoll: ``order`` (jetzt bestellen - auch ohne bezahlte Rechnung oder bei
    ausgeschaltetem Schalter), ``stop``, ``resume``, ``size``."""
    # Pflicht-Grund nur, wo etwas Kosten auslöst oder abbricht (Bestellen, Stoppen); „Wieder aufnehmen“ und „Größe
    # ändern“ folgen der Regel „Grund optional“ (Entscheidung Obmann 27.10.2026) - im Protokoll stehen sie trotzdem.
    text = shop_common.clean_reason(reason, required=action in ("order", "stop"))
    row = await db.club_shirts.find_one({"id": shirt_id}, LIST_FIELDS)
    if not row:
        raise LookupError("Eintrag nicht gefunden.")
    if action == "order":
        if row["status"] not in OPEN:
            raise ClubShirtError("Nur ein offener Eintrag lässt sich bestellen.")
        result = await place(db, row, actor_id=actor["id"], why=f"Von Hand: {text}")
        if result.get("status") != ORDERED:
            raise ClubShirtError(result.get("order_error") or "Gerade bestellt ein anderer Lauf - bitte neu laden.")
    elif action == "stop":
        if row["status"] not in OPEN:
            raise ClubShirtError("Nur ein offener Eintrag lässt sich stoppen - eine Bestellung storniert die Bestellübersicht.")
        await _stop(db, row, actor_id=actor["id"], reason=text)
    elif action == "resume":
        if row["status"] != STOPPED or row.get("order_id"):
            raise ClubShirtError("Nur ein gestoppter Eintrag ohne Bestellung lässt sich wieder aufnehmen.")
        await db.club_shirts.update_one({"id": row["id"], "status": STOPPED},
                                        {"$set": {"status": WAITING_SIZE if row.get("invoice") and not row.get("size")
                                                  else WAITING_PAYMENT, "stop_reason": None, "attention": None},
                                         "$push": {"history": _history(actor["id"], "resumed", text)}})
    elif action == "size":
        if row["status"] not in OPEN and row["status"] != STOPPED:
            raise ClubShirtError("Nach der Bestellung ändert sich die Größe nicht mehr.")
        clean = clean_size(size, [choice["size"] for choice in await size_choices(db)])
        await db.club_shirts.update_one({"id": row["id"], "status": row["status"]},
                                        {"$set": {"size": clean}, "$push": {"history": _history(actor["id"], "size", clean)}})
    else:
        raise ClubShirtError("Unbekannte Aktion.")
    await shop_common.record_admin_action(db, "shop.club_shirt.action", actor_id=actor["id"], target_id=row["id"],
                                          reason=reason, data={"action": action, "from": row["status"]})
    return await db.club_shirts.find_one({"id": row["id"]}, LIST_FIELDS)


async def admin_list(db, *, limit: int = 200) -> dict:
    rows = await db.club_shirts.find({}, {**LIST_FIELDS, "history": 0}).sort("created_at", -1).to_list(limit)
    users = {user["id"]: user for user in await db.users.find(
        {"id": {"$in": [row["user_id"] for row in rows]}}, {"_id": 0, "id": 1, "display_name": 1, "username": 1}).to_list(None)}
    out = []
    for row in rows:
        user = users.get(row["user_id"]) or {}
        out.append({**row, "name": user.get("display_name") or user.get("username") or "unbekannt",
                    "status_label": STATUS_LABELS.get(row["status"], row["status"]),
                    "attention_text": NOTE_TEXTS.get(row.get("attention") or "")})
    config = await load_config(db)
    return {"shirts": out, "config": config, "sizes": [c["size"] for c in await size_choices(db, config)],
            "status_labels": STATUS_LABELS}
