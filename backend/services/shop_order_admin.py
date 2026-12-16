"""Bestellübersicht für Finanzen (#1723): Filter, Schnellfilter, Aktionen, Notizen und CSV-Export.

Baut auf der Statusmaschine (``services/shop_order_status``, #1716) auf - hier wird kein Stand selbst gesetzt.

- **Liste** ohne Anschriften und Namen (``shop_orders.LIST_FIELDS``). Filter: Stand, Zeitraum (Tag des Anlegens,
  Wiener Uhr), Art des Kaufs, Produkt und Quelle (Käufer, Verein, Gewinn - Bestellungen ohne ``order_source`` sind
  Käufe, Verein und Gewinn kommen mit #1699 Stufe 2).
- **Schnellfilter** (``QUICK``) für die Aufgaben von Finanzen: wartet auf Freigabe, Fehler, Prüffall, angehalten.
  „Angehalten“ ist eine Bestellung, die Printful angehalten hat (Markierung ``attention`` aus den Webhooks, #1720);
  sie zählt nicht zusätzlich als „Fehler“. Prüffall: Preis geändert, Vorab-Prüfung mit Warnung oder Fehler, oder eine
  andere offene Markierung.
- **Aktionen** von Finanzen gehen nur über ``transition`` mit Grund und Version. Erlaubt sind „erneut versuchen“
  (zurück in die Freigabe oder zur Zahlung) und „stornieren“ - Stornieren nur, solange kein Auftrag bei Printful
  besteht; danach gehört es zu Storno und Retoure (#1721). Die Auslösung bei Printful selbst kommt mit #1718.
  Eine Aktion erledigt die Markierung ``attention``; die Markierung bleibt im Verlauf (Ereignis).
- **Notiz:** ein Ereignis ``order.note`` im Verlauf - ohne Namen und Anschrift (Mail-Adressen werden gekürzt); sie bleibt
  auch nach einer Kontolöschung als Nachweis stehen.
- **Rückfrage** an den Käufer (#1722): fehlt etwas (Anschrift, Bestätigung des Gamertags, Angaben für Printful), löst
  Finanzen eine Rückfrage aus. Sie steht als Ereignis ``order.query`` im Verlauf, je Anlass höchstens einmal; die
  Meldung an den Käufer schickt der Postausgang (``shop_notifications``). Nicht bei abgeschlossenen Bestellungen und
  nicht nach der Kontolöschung.
- **CSV** für den Kassier: keine Anschrift, kein Name, keine Bankdaten, keine Konto-Kennung.
"""
from __future__ import annotations

from typing import Any

from services import (billing_orders, shop_billing, shop_buyer_mockups, shop_catalog, shop_mockups, shop_notifications,
                      shop_order_status as status_machine, shop_orders, shop_precheck, shop_print_files)
from services.date_text import format_official_moment
from services.log_safe import mask_addresses
from services.shop_common import ShopConflict, ShopError
from services.shop_order_events import append_event

SOURCE_LABELS = {"buyer": "Käufer", "club": "Verein", "prize": "Gewinn"}
BUYER_KIND_LABELS = {"member": "Mitglied", "public": "öffentlich"}
HOLD_SOURCES = ("printful:order_put_hold", "printful:order_put_hold_approval", "printful:shipment_put_hold",
                "printful:shipment_put_hold_approval")
OPEN_STATES = [state for state in status_machine.LABELS if state not in status_machine.CLOSED]
QUICK_LABELS = {"release": "wartet auf Freigabe", "failed": "Fehler", "review": "Prüffall", "held": "angehalten"}
QUICK: dict[str, dict] = {
    "release": {"status": status_machine.AWAITING_RELEASE},
    "failed": {"status": status_machine.FAILED, "attention.source": {"$nin": list(HOLD_SOURCES)}},
    "review": {"status": {"$in": OPEN_STATES}, "$or": [
        {"status": status_machine.PRICE_CHANGED},
        {"precheck.result": {"$in": ["warning", "failed"]}},
        {"attention": {"$exists": True}, "attention.source": {"$nin": list(HOLD_SOURCES)},
         "status": {"$ne": status_machine.FAILED}},
    ]},
    "held": {"status": {"$in": OPEN_STATES}, "attention.source": {"$in": list(HOLD_SOURCES)}},
}
# Was Finanzen aus welchem Stand tun darf - die Statusmaschine prüft trotzdem jeden Übergang.
ACTIONS: dict[str, dict[str, str]] = {
    status_machine.FAILED: {status_machine.AWAITING_RELEASE: "Erneut versuchen (zurück in die Freigabe)",
                            status_machine.AWAITING_PAYMENT: "Zurück zur Zahlung"},
    status_machine.PRICE_CHANGED: {status_machine.AWAITING_RELEASE: "Zum neuen Preis freigeben",
                                   status_machine.AWAITING_PAYMENT: "Zurück zur Zahlung"},
}
CANCEL_LABEL = "Stornieren"
CANCEL_AT_PRINTFUL = ("Bei Printful besteht schon ein Auftrag - Storno und Retoure laufen über die Reklamation, nicht "
                      "über diese Übersicht.")
NOTE_MAX = 1000
LIST_LIMIT = 200
EXPORT_COLUMNS = ("Bestellung", "Angelegt am", "Stand", "Art des Kaufs", "Quelle", "Positionen", "Waren", "Aufschlag",
                  "Versand", "Gesamt", "Rechnung", "Zahlungsstand", "Bezahlt am")


def _day_period(date_from: str | None, date_to: str | None) -> dict:
    """Der Zeitraum wie im Export der Finanzen (Wiener Tage, ganztägig) - als Bedingung auf ``created_at``.
    ValueError bei einem Tag, den es nicht gibt, oder „von“ nach „bis“."""
    period = billing_orders.export_period(date_from, date_to)
    return {"created_at": period["invoiced_at"]} if period else {}


async def build_query(db, *, status: str | None = None, quick: str | None = None, date_from: str | None = None,
                      date_to: str | None = None, buyer_kind: str | None = None, product_id: str | None = None,
                      source: str | None = None) -> dict:
    parts: list[dict] = []
    if status:
        if status not in status_machine.LABELS:
            raise ShopError("Unbekannter Stand.")
        parts.append({"status": status})
    if quick:
        if quick not in QUICK:
            raise ShopError("Unbekannter Schnellfilter.")
        parts.append(QUICK[quick])
    if buyer_kind:
        if buyer_kind not in BUYER_KIND_LABELS:
            raise ShopError("Unbekannte Art des Kaufs.")
        parts.append({"frozen.buyer_kind": buyer_kind})
    if source:
        if source not in SOURCE_LABELS:
            raise ShopError("Unbekannte Quelle.")
        parts.append({"order_source": {"$in": [None, "buyer"]}} if source == "buyer" else {"order_source": source})
    if product_id:
        ids = await db.shop_order_items.distinct("order_id", {"product_id": product_id})
        parts.append({"id": {"$in": ids}})
    period = _day_period(date_from, date_to)
    if period:
        parts.append(period)
    if not parts:
        return {}
    return parts[0] if len(parts) == 1 else {"$and": parts}


async def quick_counts(db) -> dict[str, int]:
    return {key: int(await db.shop_orders.count_documents(query)) for key, query in QUICK.items()}


def source_of(order: dict) -> str:
    return order.get("order_source") or "buyer"


def list_row(order: dict) -> dict:
    """Eine Zeile der Liste - ohne Anschrift und ohne Konto-Kennung."""
    frozen = order.get("frozen") or {}
    precheck = order.get("precheck") or {}
    attention = order.get("attention") or None
    return {
        "id": order["id"], "number": shop_billing.order_number(order), "status": order.get("status"),
        "status_label": status_machine.label(order.get("status")), "status_version": status_machine.version_of(order),
        "created_at": order.get("created_at"), "status_changed_at": order.get("status_changed_at"),
        "buyer_kind": frozen.get("buyer_kind"), "source": source_of(order),
        "total_cents": frozen.get("total_cents"), "currency": frozen.get("currency") or "EUR",
        "item_count": order.get("item_count"), "invoice_ref": order.get("invoice_ref"),
        "payment_state": order.get("payment_state"), "precheck_result": precheck.get("result"),
        "attention": {"reason": attention.get("reason"), "held": attention.get("source") in HOLD_SOURCES}
        if isinstance(attention, dict) else None,
        "printful_order_id": order.get("printful_order_id"),
    }


async def list_view(db, query: dict, *, limit: int = LIST_LIMIT) -> list[dict]:
    rows = await db.shop_orders.find(query, shop_orders.LIST_FIELDS).sort("created_at", -1).to_list(limit)
    return [list_row(order) for order in rows]


def actions_for(order: dict) -> list[dict]:
    """Was Finanzen aus dem aktuellen Stand anbieten kann. Ohne Zahlung keine Freigabe (die Statusmaschine sagt es)."""
    current = order.get("status")
    paid = bool(order.get("paid_at"))
    # Freigabe nur bezahlt (Statusmaschine), zurück zur Zahlung nur unbezahlt - sonst wartete eine bezahlte Bestellung
    # wieder auf Geld (QA #2836).
    out = [{"target": target, "label": label} for target, label in ACTIONS.get(current, {}).items()
           if status_machine.allowed(current, target)
           and (target not in status_machine.REQUIRES_PAYMENT or paid)
           and (target != status_machine.AWAITING_PAYMENT or not paid)]
    if status_machine.allowed(current, status_machine.CANCELLED) and not order.get("printful_order_id"):
        out.append({"target": status_machine.CANCELLED, "label": CANCEL_LABEL})
    return out


async def act(db, order_id: str, target: str, *, actor_id: str, reason: str, expected_version: int) -> dict:
    """Eine Aktion von Finanzen: nur, was ``actions_for`` anbietet, immer mit Grund und Version."""
    order = await shop_orders.get_order(db, order_id)
    if not order:
        raise LookupError("Bestellung nicht gefunden.")
    if target == status_machine.CANCELLED and order.get("printful_order_id"):
        raise ShopError(CANCEL_AT_PRINTFUL)
    if target not in {action["target"] for action in actions_for(order)}:
        if order.get("status") == target:
            return order  # schon dort - wie die Statusmaschine: kein zweites Ereignis
        raise ShopError(f"Aus „{status_machine.label(order.get('status'))}“ geht das hier nicht.")
    updated, changed = await status_machine.transition(db, order_id, target, actor_id=actor_id, source="finance",
                                                       reason=reason, expected_version=expected_version)
    if changed and order.get("attention"):
        await resolve_attention(db, updated, actor_id=actor_id, why=f"Aktion: {status_machine.label(target)}")
        updated.pop("attention", None)
    return updated


async def resolve_attention(db, order: dict, *, actor_id: str, why: str) -> None:
    attention = order.get("attention")
    if not isinstance(attention, dict):
        return
    await db.shop_orders.update_one({"id": order["id"], "attention.at": attention.get("at")},
                                    {"$unset": {"attention": ""}})
    await append_event(db, order["id"], "order.attention_resolved", actor_id=actor_id,
                       data={"reason": attention.get("reason"), "source": attention.get("source"), "why": why})


async def add_note(db, order_id: str, text: Any, *, actor_id: str, resolve: bool = False) -> dict:
    clean = mask_addresses(" ".join(str(text or "").split()))[:NOTE_MAX]
    if len(clean) < 2:
        raise ShopError("Bitte eine Notiz schreiben.")
    order = await shop_orders.get_order(db, order_id)
    if not order:
        raise LookupError("Bestellung nicht gefunden.")
    event, _ = await append_event(db, order_id, "order.note", actor_id=actor_id, data={"text": clean})
    if resolve:
        await resolve_attention(db, order, actor_id=actor_id, why="Notiz")
    return event


QUERY_ASKED = "Diese Rückfrage ist schon an den Käufer gegangen."
QUERY_CLOSED = "Die Bestellung ist abgeschlossen - eine Rückfrage geht nicht mehr."


def query_topics(events: list[dict] | None = None) -> list[dict]:
    """Die Anlässe einer Rückfrage mit „schon gefragt“ (Zeitpunkt) aus dem Verlauf."""
    asked = {(row.get("data") or {}).get("topic"): row.get("at") for row in events or []
             if row.get("kind") == "order.query"}
    return [{"key": key, "label": label, "asked_at": asked.get(key)}
            for key, (label, _text) in shop_notifications.QUERY_TOPICS.items()]


async def ask_buyer(db, order_id: str, topic: Any, *, actor_id: str) -> dict:
    """Rückfrage an den Käufer - je Anlass einmal. Schreibt nur das Ereignis; die Meldung schickt der Postausgang."""
    topic = str(topic or "")
    if topic not in shop_notifications.QUERY_TOPICS:
        raise ShopError("Unbekannter Anlass für die Rückfrage.")
    order = await shop_orders.get_order(db, order_id)
    if not order:
        raise LookupError("Bestellung nicht gefunden.")
    if order.get("status") in status_machine.CLOSED or order.get("anonymized_at") or not order.get("user_id"):
        raise ShopConflict(QUERY_CLOSED)
    event, created = await append_event(db, order_id, "order.query", actor_id=actor_id, event_key=f"query:{topic}",
                                        data={"topic": topic})
    if not created:
        raise ShopConflict(QUERY_ASKED)
    return event


def _euro(cents: Any) -> str:
    if cents is None:
        return ""
    return f"{int(cents) / 100:.2f}".replace(".", ",")


def export_cells(order: dict) -> tuple:
    frozen = order.get("frozen") or {}
    return (
        shop_billing.order_number(order), format_official_moment(order.get("created_at")), status_machine.label(order.get("status")),
        BUYER_KIND_LABELS.get(frozen.get("buyer_kind"), frozen.get("buyer_kind") or ""),
        SOURCE_LABELS.get(source_of(order), source_of(order)), order.get("item_count") or 0,
        _euro(frozen.get("items_cents")), _euro(frozen.get("markup_cents")), _euro(frozen.get("shipping_cents")),
        _euro(frozen.get("total_cents")), order.get("invoice_ref") or "",
        billing_orders.PAYMENT_STATE_LABELS.get(order.get("payment_state") or "", ""), format_official_moment(order.get("paid_at")),
    )


async def export_rows(db, query: dict) -> list[dict]:
    return await db.shop_orders.find(query, shop_orders.LIST_FIELDS).sort("created_at", 1).to_list(None)


async def with_file_links(db, items: list[dict]) -> list[dict]:
    """Je Druckdatei einer Position die Adresse zum Ansehen (Gamertag-Datei bzw. Grunddatei) - abgeschaltete
    Adressen (Aufbewahrung, Kontolöschung) bleiben leer."""
    ids = [row.get("file_id") for item in items for row in item.get("print_files") or [] if row.get("file_id")]
    rows = {row["id"]: row async for row in db.shop_print_files.find({"id": {"$in": ids}}, {"_id": 0})} if ids else {}
    out = []
    for item in items:
        files = []
        for row in item.get("print_files") or []:
            stored = rows.get(row.get("file_id"))
            usable = stored and not stored.get("public_disabled_at")
            files.append({**row, "url": shop_print_files.public_path(stored) if usable else None})
        out.append({**item, "print_files": files})
    return out


async def with_mockups(db, order_id: str, items: list[dict]) -> list[dict]:
    """Je Position ein Bild für die Einzelansicht (#1723): mit Gamertag das Mockup, das der Käufer vor dem Bestellen
    bestätigt hat (``gamertag``); sonst - oder wenn es nach der Aufbewahrung weg ist - die aktuellen Bilder des Produkts
    in der Farbe der Variante (``standard``, Stand von heute). Nichts davon: ``None``."""
    personal = await shop_buyer_mockups.for_order(db, order_id, items)
    colors: dict[str, str | None] = {}
    out = []
    for item in items:
        views = personal.get(item.get("id"))
        if views:
            out.append({**item, "mockup": {"kind": "gamertag", "views": views}})
            continue
        variant_id = item.get("variant_id")
        if variant_id and variant_id not in colors:
            variant = await shop_catalog.get_variant(db, variant_id)
            colors[variant_id] = (variant or {}).get("color")
        images = await shop_mockups.color_images(db, item.get("product_id"), colors.get(variant_id))
        missing = bool(item.get("gamertag"))
        mockup = {"kind": "standard", "views": images, "gamertag_missing": missing} if images else None
        if mockup is None and item.get("gamertag"):
            mockup = {"kind": "none", "views": [], "gamertag_missing": True}
        out.append({**item, "mockup": mockup})
    return out


def detail_extras(order: dict) -> dict:
    return {"number": shop_billing.order_number(order), "source": source_of(order),
            "payment_label": billing_orders.PAYMENT_STATE_LABELS.get(order.get("payment_state") or "", ""),
            "actions": actions_for(order), "precheck": shop_precheck.view(order)}
