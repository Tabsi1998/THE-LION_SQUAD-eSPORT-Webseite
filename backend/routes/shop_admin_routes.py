"""Shop im Adminbereich (#1704): nur der Bereich „Finanzen“ (``finance``, mit Zwei-Faktor) - Club-Admin und Superadmin
bringen ihn mit, andere bekommen ihn als Freigabe. Kein eigener Bereich.

Dieses Fundament liest Produkte und Bestellungen und legt Produkte und Varianten an bzw. ändert sie. Jede Änderung
braucht einen Grund und steht im Protokoll der Adminaktionen (``services/shop_catalog``); Lesen ist keine
Adminaktion. Die Bestellliste zeigt keine Anschriften. Öffentliche Shop-Routen gibt es nicht - der Shop bleibt von
außen unsichtbar, bis die Shop-Seiten (#1712) stehen; die fragen dann ``services/shop_access``.

Einstellungen (#1706, ``services/shop_config``): Stufe, Notschalter, Preise, Printful-Zugang. Jede Änderung mit Grund
als Aktion ``shop.config``. „Öffentlich“ und die Freigabe „Steuer geklärt“ nur Superadmin; den Printful-Zugang
hinterlegt nur, wer zusätzlich den Bereich System hat. Alle Routen hängen trotzdem an ``require_area("finance")``
(Regel 3 in ``scripts/check-code-patterns.py``); die strengeren Rechte prüft die Route selbst.
"""
from __future__ import annotations

import csv
import io
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StrictInt, field_validator

from auth import require_area
from database import get_db
from models import now_utc
from routes.finance_routes import dolibarr_invoice_url
from services import (club_shirts, dolibarr_billing, printful_client, shop_buyer_mockups, shop_catalog, shop_common,
                      shop_config, shop_order_admin, shop_order_status, shop_orders, shop_precheck, shop_products)
from services.csv_safe import safe_cell
from services.dolibarr_client import load_settings
from services.dolibarr_policy import CLUB_TZ
from services.permissions import can_use_area, is_superadmin
from services.shop_common import ShopConflict, ShopError

router = APIRouter(prefix="/api/admin/shop", tags=["shop"])
# Mockups mit Gamertag sind Personendaten: nie zwischenspeichern, nie als etwas anderes deuten.
MOCKUP_HEADERS = {"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store",
                  "Content-Security-Policy": "default-src 'none'; sandbox", "Referrer-Policy": "no-referrer"}


class Reasoned(BaseModel):
    """Grund optional - Pflicht nur bei kritischen Schritten, das prüfen die Services (Entscheidung Obmann 27.10.2026).
    Unbekannte Felder (etwa ein Preis an falscher Stelle) werden abgelehnt."""
    model_config = {"extra": "forbid"}

    reason: str = Field("", max_length=500)

    @field_validator("reason")
    @classmethod
    def _reason_trimmed(cls, value: str) -> str:
        return value.strip()


class Noted(BaseModel):
    """Produkte und Varianten (#1707): Grund optional (Entscheidung Obmann 27.10.2026) - wer, wann und was stehen
    trotzdem im Protokoll. Unbekannte Felder werden weiter abgelehnt."""
    model_config = {"extra": "forbid"}

    reason: str = Field("", max_length=500)


class SizeChartRow(BaseModel):
    model_config = {"extra": "forbid"}

    size: str = Field(..., max_length=40)
    values: list[float | None] = Field(default_factory=list, max_length=shop_catalog.SIZE_CHART_MEASURES)


class SizeChart(BaseModel):
    """Größentabelle (#1712): Maße in cm je Größe - die genaue Prüfung macht ``shop_catalog.clean_size_chart``."""
    model_config = {"extra": "forbid"}

    measures: list[str] = Field(default_factory=list, max_length=shop_catalog.SIZE_CHART_MEASURES)
    rows: list[SizeChartRow] = Field(default_factory=list, max_length=shop_catalog.SIZE_CHART_ROWS)
    note: str | None = Field(None, max_length=300)


class ProductFields(Noted):
    """Den Stand gibt es hier nicht: ihn ändert nur die Prüfung (``POST /products/{id}/status``, #1707).
    ``markup_cents: null`` heißt „der allgemeine öffentliche Aufschlag gilt“; ein Wert (auch 0) ersetzt ihn."""
    title: str | None = Field(None, min_length=1, max_length=120)
    description: str | None = Field(None, max_length=2000)
    visibility: Literal["hidden", "members", "public"] | None = None
    personalization: Literal["none", "gamertag", "member_number", "both"] | None = None
    base_price_cents: int | None = Field(None, ge=0, le=shop_catalog.MAX_PRICE_CENTS)
    markup_cents: int | None = Field(None, ge=0, le=shop_catalog.MAX_MARKUP_CENTS)
    tax_profile: str | None = Field(None, max_length=20)
    design_key: str | None = Field(None, max_length=80)
    size_chart: SizeChart | None = None  # Größentabelle in cm (#1712); null entfernt sie


class ProductCreate(ProductFields):
    slug: str | None = Field(None, min_length=1, max_length=80)
    title: str = Field(..., min_length=1, max_length=120)


class ProductUpdate(ProductFields):
    slug: str | None = Field(None, min_length=1, max_length=80)


class VariantFields(Noted):
    label: str | None = Field(None, min_length=1, max_length=80)
    size: str | None = Field(None, max_length=40)
    color: str | None = Field(None, max_length=40)
    price_cents: int | None = Field(None, ge=0, le=shop_catalog.MAX_PRICE_CENTS)
    active: bool | None = None


class VariantCreate(VariantFields):
    sku: str = Field(..., min_length=1, max_length=64)
    label: str = Field(..., min_length=1, max_length=80)


class VariantUpdate(VariantFields):
    sku: str | None = Field(None, min_length=1, max_length=64)


def _fields(body: BaseModel) -> dict:
    """Nur, was die Anfrage wirklich mitgibt - ein weggelassenes Feld bleibt, ``null`` leert es."""
    return {key: value for key, value in body.model_dump(exclude_unset=True).items() if key != "reason"}


def _refused(exc: Exception) -> HTTPException:
    if isinstance(exc, LookupError):
        return HTTPException(404, str(exc))
    if isinstance(exc, ShopConflict):
        return HTTPException(409, str(exc))
    return HTTPException(400, str(exc))


@router.get("/products")
async def list_products(me: dict = Depends(require_area("finance"))):
    db = get_db()
    return {"products": await shop_catalog.list_products(db), "overview": await shop_products.list_view(db),
            "statuses": shop_catalog.STATUSES, "visibilities": shop_catalog.VISIBILITIES,
            "labels": {"statuses": shop_catalog.STATUS_LABELS, "visibilities": shop_catalog.VISIBILITY_LABELS,
                       "personalizations": shop_catalog.PERSONALIZATION_LABELS}}


@router.post("/products")
async def create_product(body: ProductCreate, me: dict = Depends(require_area("finance"))):
    try:
        product = await shop_catalog.create_product(get_db(), _fields(body), actor_id=me["id"], reason=body.reason)
    except (ShopError, LookupError) as exc:
        raise _refused(exc) from exc
    return {"product": product}


@router.get("/products/{product_id}")
async def product_detail(product_id: str, me: dict = Depends(require_area("finance"))):
    """Das Produkt mit allem für den geführten Aufbau (#1707): Varianten mit Einkauf und Preisen, Platzierungen,
    Designs je Farbe, Vorab-Prüfung und Stand des Abgleichs."""
    try:
        return await shop_products.admin_view(get_db(), product_id)
    except LookupError as exc:
        raise HTTPException(404, "Produkt nicht gefunden.") from exc


@router.patch("/products/{product_id}")
async def update_product(product_id: str, body: ProductUpdate, me: dict = Depends(require_area("finance"))):
    try:
        product, changed = await shop_catalog.update_product(get_db(), product_id, _fields(body), actor_id=me["id"],
                                                             reason=body.reason)
    except (ShopError, LookupError) as exc:
        raise _refused(exc) from exc
    return {"product": product, "changed": changed}


@router.post("/products/{product_id}/variants")
async def create_variant(product_id: str, body: VariantCreate, me: dict = Depends(require_area("finance"))):
    try:
        variant = await shop_catalog.create_variant(get_db(), product_id, _fields(body), actor_id=me["id"],
                                                    reason=body.reason)
    except (ShopError, LookupError) as exc:
        raise _refused(exc) from exc
    return {"variant": variant}


@router.patch("/variants/{variant_id}")
async def update_variant(variant_id: str, body: VariantUpdate, me: dict = Depends(require_area("finance"))):
    try:
        variant, changed = await shop_catalog.update_variant(get_db(), variant_id, _fields(body), actor_id=me["id"],
                                                             reason=body.reason)
    except (ShopError, LookupError) as exc:
        raise _refused(exc) from exc
    return {"variant": variant, "changed": changed}


# ---------------------------------------------------------------- Einstellungen (#1706)

class ConfigUpdate(Reasoned):
    stage: Literal["off", "admins", "members", "public"] | None = None
    orders_to_printful: bool | None = Field(None, strict=True)
    public_markup_cents: int | None = Field(None, ge=0, le=shop_config.MAX_PUBLIC_MARKUP_CENTS)
    fallback_shipping_cents: int | None = Field(None, ge=1, le=shop_config.MAX_FALLBACK_SHIPPING_CENTS)
    min_price_cents: int | None = Field(None, ge=1, le=shop_config.MAX_MIN_PRICE_CENTS)
    # Toleranz bei Preisänderung vor dem Auslösen (#2135), 0 bis 100 €.
    price_tolerance_cents: int | None = Field(None, ge=0, le=shop_config.MAX_PRICE_TOLERANCE_CENTS)
    # Warenkorb (#1713, #2971): höchste Menge je Position und Tage bis zum Verfall. Leer ist nicht erlaubt.
    cart_max_quantity: StrictInt | None = Field(None, ge=1, le=shop_config.MAX_CART_QUANTITY)
    cart_expiry_days: StrictInt | None = Field(None, ge=1, le=shop_config.MAX_CART_EXPIRY_DAYS)
    # Zahlungserinnerungen (#1722): Tage ab Rechnung, leer = keine. Die genaue Prüfung macht ``shop_config``.
    payment_reminder_days: list[StrictInt] | None = Field(None, max_length=shop_config.MAX_REMINDERS)
    # Steuerregeln (#1701): Profil für Versand und Zusatzkosten, Pflichttext der Rechnung, jährliche Umsatzgrenze.
    shipping_tax_profile: Literal["none", "standard", "reduced"] | None = None
    invoice_tax_note: str | None = Field(None, max_length=shop_config.MAX_TAX_NOTE_LENGTH + 20)
    revenue_limit_cents: StrictInt | None = Field(None, ge=1, le=shop_config.MAX_REVENUE_LIMIT_CENTS)


class TaxClearance(Reasoned):
    cleared: bool = Field(..., strict=True)


class PrintfulKey(Reasoned):
    api_key: str = Field(..., min_length=shop_config.MIN_KEY_LENGTH, max_length=shop_config.MAX_KEY_LENGTH + 20)


class WebhookSecret(Reasoned):
    # Leer entfernt das Geheimnis (Grund Pflicht); sonst der Hex-Text aus der Webhook-Einrichtung bei Printful.
    secret: str = Field("", max_length=shop_config.WEBHOOK_SECRET_LENGTHS[1] + 20)


ACCESS_NEEDS_SYSTEM = "Den Printful-Zugang hinterlegt, wer den Bereich „System“ hat (Club-Admin, Superadmin)."
ONLY_SUPERADMIN_TAX = "Die Freigabe „Steuer geklärt“ setzt nur der Superadmin."


async def _rates_confirmed(db) -> bool:
    """„Steuersätze geprüft“ aus den Rechnungsangaben (#322) - Voraussetzung für „Steuer geklärt“ (#1701)."""
    return dolibarr_billing.tax_confirmed(await load_settings(db))


async def _config_answer(me: dict, config: dict | None = None, **extra) -> dict:
    db = get_db()
    view = await shop_config.admin_view(db, config if config is not None else await shop_config.load(db),
                                        is_superadmin=is_superadmin(me),
                                        can_edit_access=await can_use_area(me, "system", db=db),
                                        rates_confirmed=await _rates_confirmed(db))
    return {**view, **extra}


def _config_refused(exc: Exception) -> HTTPException:
    if isinstance(exc, shop_config.ShopForbidden):
        return HTTPException(403, str(exc))
    return _refused(exc)


@router.get("/config")
async def read_config(me: dict = Depends(require_area("finance"))):
    """Stufe, Notschalter, Preise, Zugang und Status - ohne Schlüssel. Lesen ist keine Adminaktion."""
    return await _config_answer(me)


@router.patch("/config")
async def update_config(body: ConfigUpdate, me: dict = Depends(require_area("finance"))):
    """Stufe, Notschalter, öffentlicher Aufschlag, Ersatzpauschale. „Öffentlich“ nur Superadmin und nur mit Freigabe."""
    try:
        config, changed = await shop_config.update(get_db(), _fields(body), actor=me, is_superadmin=is_superadmin(me),
                                                   reason=body.reason)
    except ShopError as exc:
        raise _config_refused(exc) from exc
    return await _config_answer(me, config, changed=changed)


@router.put("/config/tax-clearance")
async def set_tax_clearance(body: TaxClearance, me: dict = Depends(require_area("finance"))):
    """Freigabe „Steuer geklärt“ (#1701) - nur Superadmin, mit Grund."""
    if not is_superadmin(me):
        raise HTTPException(403, ONLY_SUPERADMIN_TAX)
    try:
        config = await shop_config.set_tax_clearance(get_db(), body.cleared, actor=me, reason=body.reason,
                                                     rates_confirmed=await _rates_confirmed(get_db()))
    except ShopError as exc:
        raise _config_refused(exc) from exc
    return await _config_answer(me, config)


async def _require_system(me: dict) -> None:
    if not await can_use_area(me, "system", db=get_db()):
        raise HTTPException(403, ACCESS_NEEDS_SYSTEM)


@router.put("/config/printful-key")
async def set_printful_key(body: PrintfulKey, me: dict = Depends(require_area("finance"))):
    """Schlüssel verschlüsselt speichern; er kommt nie zurück - nur „hinterlegt seit …“."""
    await _require_system(me)
    try:
        config = await shop_config.set_printful_key(get_db(), body.api_key, actor=me, reason=body.reason)
    except ShopError as exc:
        raise _config_refused(exc) from exc
    return await _config_answer(me, config)


@router.post("/config/printful-key/remove")
async def remove_printful_key(body: Reasoned, me: dict = Depends(require_area("finance"))):
    await _require_system(me)
    try:
        config = await shop_config.remove_printful_key(get_db(), actor=me, reason=body.reason)
    except ShopError as exc:
        raise _config_refused(exc) from exc
    return await _config_answer(me, config)


@router.put("/config/printful-webhook-secret")
async def set_printful_webhook_secret(body: WebhookSecret, me: dict = Depends(require_area("finance"))):
    """Webhook-Geheimnis (#1720) verschlüsselt speichern oder entfernen - wie der Schlüssel nur mit Bereich „System“;
    es kommt nie zurück."""
    await _require_system(me)
    try:
        config = await shop_config.set_webhook_secret(get_db(), body.secret or None, actor=me, reason=body.reason)
    except ShopError as exc:
        raise _config_refused(exc) from exc
    return await _config_answer(me, config)


@router.post("/config/printful-test")
async def test_printful(me: dict = Depends(require_area("finance"))):
    """Verbindung testen: ein lesender Aufruf bei Printful. Schreibt nichts dort und braucht keinen Notschalter."""
    db = get_db()
    key = await shop_config.printful_api_key(db)
    if not key:
        raise HTTPException(409, "Kein lesbarer Printful-Schlüssel hinterlegt.")
    result = await printful_client.PrintfulClient(key).check_connection()
    await shop_config.record_test(db, result)
    return await _config_answer(me, result=result)


# ---------------------------------------------------------------- Bestellungen (#1723)

ORDER_DAY = r"^\d{4}-\d{2}-\d{2}$"


async def _order_query(db, status, quick, date_from, date_to, buyer_kind, product, source) -> dict:
    try:
        return await shop_order_admin.build_query(db, status=status, quick=quick, date_from=date_from,
                                                  date_to=date_to, buyer_kind=buyer_kind, product_id=product,
                                                  source=source)
    except ValueError as exc:
        # ShopError (unbekannter Filter) und der Zeitraum aus der Finanzübersicht - beides deutsch.
        raise HTTPException(400, str(exc) if isinstance(exc, ShopError) or str(exc).startswith("Der Zeitraum")
                            else "Diesen Tag gibt es nicht.") from exc


@router.get("/orders")
async def list_orders(status: str | None = Query(None, max_length=40), quick: str | None = Query(None, max_length=20),
                      date_from: str | None = Query(None, alias="from", pattern=ORDER_DAY),
                      date_to: str | None = Query(None, alias="to", pattern=ORDER_DAY),
                      buyer_kind: str | None = Query(None, max_length=20), product: str | None = Query(None, max_length=80),
                      source: str | None = Query(None, max_length=20), me: dict = Depends(require_area("finance"))):
    """Bestellungen ohne Anschriften und Namen - die stehen nur in der Einzelansicht. Dazu die Zahlen der
    Schnellfilter und die Auswahl für die Filter. Lesen der Liste ist keine Adminaktion."""
    db = get_db()
    query = await _order_query(db, status, quick, date_from, date_to, buyer_kind, product, source)
    products = await db.shop_products.find({}, {"_id": 0, "id": 1, "title": 1}).sort("title", 1).to_list(500)
    return {"orders": await shop_order_admin.list_view(db, query), "limit": shop_order_admin.LIST_LIMIT,
            "quick": await shop_order_admin.quick_counts(db), "quick_labels": shop_order_admin.QUICK_LABELS,
            "status_labels": shop_orders.STATUS_LABELS, "source_labels": shop_order_admin.SOURCE_LABELS,
            "buyer_kind_labels": shop_order_admin.BUYER_KIND_LABELS, "products": products}


@router.get("/orders/export.csv")
async def export_orders(status: str | None = Query(None, max_length=40), quick: str | None = Query(None, max_length=20),
                        date_from: str | None = Query(None, alias="from", pattern=ORDER_DAY),
                        date_to: str | None = Query(None, alias="to", pattern=ORDER_DAY),
                        buyer_kind: str | None = Query(None, max_length=20),
                        product: str | None = Query(None, max_length=80), source: str | None = Query(None, max_length=20),
                        me: dict = Depends(require_area("finance"))):
    """Die Auswahl für den Kassier: ohne Anschrift, Namen, Bankdaten und Konto-Kennung. Das Protokoll nennt die
    Auswahl und die Zahl der Zeilen."""
    db = get_db()
    query = await _order_query(db, status, quick, date_from, date_to, buyer_kind, product, source)
    rows = await shop_order_admin.export_rows(db, query)
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    writer.writerow(shop_order_admin.EXPORT_COLUMNS)
    for row in rows:
        writer.writerow([safe_cell(cell) for cell in shop_order_admin.export_cells(row)])
    await shop_common.record_admin_action(db, "shop.order.export", actor_id=me["id"], target_id="shop_orders", reason="",
                                          data={"rows": len(rows), "from": date_from, "to": date_to, "status": status,
                                                "quick": quick, "buyer_kind": buyer_kind, "product": product,
                                                "source": source})
    period = "-".join(part for part in (date_from, date_to) if part)
    filename = f"shop-bestellungen-{period or now_utc().astimezone(CLUB_TZ).strftime('%Y-%m-%d')}"
    return Response(content="\ufeff" + buffer.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{filename}.csv"',
                             "X-Export-Rows": str(len(rows)), "Cache-Control": "no-store"})


@router.get("/orders/{order_id}")
async def order_detail(order_id: str, me: dict = Depends(require_area("finance"))):
    """Die Einzelansicht mit Anschriften - jeder Abruf steht im Protokoll der Adminaktionen (``shop.order.view``)."""
    db = get_db()
    order = await shop_orders.get_order(db, order_id)
    if not order:
        raise HTTPException(404, "Bestellung nicht gefunden.")
    for hidden in ("request_hash", "idempotency_key"):
        order.pop(hidden, None)
    await shop_common.record_admin_action(db, "shop.order.view", actor_id=me["id"], target_id=order_id, reason="")
    items = await shop_order_admin.with_mockups(db, order_id, await shop_order_admin.with_file_links(
        db, await shop_orders.items_view(db, await shop_orders.items_for(db, order_id))))
    settings = await load_settings(db)
    events = await shop_orders.events_for(db, order_id)
    return {"order": order, "items": items, **shop_order_admin.detail_extras(order),
            "precheck_rules": shop_precheck.RULES, "status_labels": shop_orders.STATUS_LABELS,
            "dolibarr_url": dolibarr_invoice_url(settings, order.get("invoice_id")),
            "events": events, "query_topics": shop_order_admin.query_topics(events)}


@router.get("/orders/{order_id}/mockups/{mockup_id}/{view}/{name}")
async def order_mockup_file(order_id: str, mockup_id: str, view: str, name: str,
                            _me: dict = Depends(require_area("finance"))):
    """Das Gamertag-Mockup einer Position (#1723) - nur, wenn es zu dieser Bestellung gehört; nie zwischengespeichert."""
    path = await shop_buyer_mockups.order_file(get_db(), order_id[:64], mockup_id[:64], view[:40], name[:16])
    if path is None:
        raise HTTPException(404, "Bild nicht gefunden.")
    return FileResponse(path, media_type="image/webp", headers=MOCKUP_HEADERS)


class OrderAction(Reasoned):
    target: str = Field(..., max_length=40)
    expected_version: int = Field(..., ge=0)


class OrderQuery(BaseModel):
    model_config = {"extra": "forbid"}

    topic: str = Field(..., max_length=40)


class OrderNote(BaseModel):
    model_config = {"extra": "forbid"}

    text: str = Field(..., min_length=2, max_length=shop_order_admin.NOTE_MAX)
    resolve_attention: bool = False


@router.post("/orders/{order_id}/action")
async def order_action(order_id: str, body: OrderAction, me: dict = Depends(require_area("finance"))):
    """Erneut versuchen, zurück zur Zahlung oder stornieren (#1723) - immer mit Grund und der gelesenen Version."""
    db = get_db()
    try:
        order = await shop_order_admin.act(db, order_id, body.target, actor_id=me["id"], reason=body.reason,
                                           expected_version=body.expected_version)
    except (ShopError, LookupError) as exc:
        raise _refused(exc) from exc
    action = "shop.order.cancel" if body.target == shop_order_status.CANCELLED else "shop.order.status"
    await shop_common.record_admin_action(db, action, actor_id=me["id"], target_id=order_id, reason=body.reason,
                                          data={"to": body.target})
    return {"order": shop_order_admin.list_row(order), "actions": shop_order_admin.actions_for(order)}


@router.post("/orders/{order_id}/notes")
async def order_note(order_id: str, body: OrderNote, me: dict = Depends(require_area("finance"))):
    """Eine Notiz in den Verlauf; auf Wunsch erledigt sie die Markierung (angehalten, Fehler von Printful)."""
    try:
        event = await shop_order_admin.add_note(get_db(), order_id, body.text, actor_id=me["id"],
                                                resolve=body.resolve_attention)
    except (ShopError, LookupError) as exc:
        raise _refused(exc) from exc
    return {"event": event}


@router.post("/orders/{order_id}/query")
async def order_query(order_id: str, body: OrderQuery, me: dict = Depends(require_area("finance"))):
    """Rückfrage an den Käufer bei fehlenden Angaben (#1722) - je Anlass einmal, Meldung mit Link zur Bestellung."""
    db = get_db()
    try:
        event = await shop_order_admin.ask_buyer(db, order_id, body.topic, actor_id=me["id"])
    except (ShopError, LookupError) as exc:
        raise _refused(exc) from exc
    await shop_common.record_admin_action(db, "shop.order.query", actor_id=me["id"], target_id=order_id, reason="",
                                          data={"topic": body.topic})
    return {"event": event, "query_topics": shop_order_admin.query_topics(await shop_orders.events_for(db, order_id))}


class PrecheckRule(BaseModel):
    off: bool
    reason: str = Field("", max_length=500)


@router.post("/orders/{order_id}/precheck")
async def run_precheck(order_id: str, me: dict = Depends(require_area("finance"))):
    """Vorab-Prüfung vor der Produktion (#1719) - wiederholbar. Mit lesbarem Printful-Schlüssel schätzt Printful neu
    (nur lesend, kein Entwurf), ohne bleibt die Preisregel eine Warnung. Ändert den Stand der Bestellung nicht."""
    db = get_db()
    key = await shop_config.printful_api_key(db)
    provider = printful_client.PrintfulClient(key) if key else None
    try:
        result = await shop_precheck.run(db, order_id, provider=provider, actor_id=me["id"])
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    await shop_common.record_admin_action(db, "shop.order.precheck", actor_id=me["id"], target_id=order_id,
                                          reason="", data={"result": result["result"]})
    return {"precheck": shop_precheck.view({"precheck": result})}


@router.put("/precheck/rules/{rule}")
async def set_precheck_rule(rule: str, body: PrecheckRule, me: dict = Depends(require_area("finance"))):
    """Eine Regel der Vorab-Prüfung ab- oder einschalten - nur der Superadmin, mit Grund (#1719)."""
    try:
        off = await shop_precheck.set_rule(get_db(), rule, off=body.off, actor=me, is_superadmin=is_superadmin(me),
                                           reason=body.reason)
    except ShopError as exc:
        raise _config_refused(exc) from exc
    return {"precheck_off": off, "rules": shop_precheck.RULES}


# ---------------------------------------------------------------- Vereins-T-Shirt beim Erstbeitritt (#2963)

class ClubShirtConfig(Reasoned):
    enabled: bool | None = Field(None, strict=True)
    product_id: str | None = Field(None, max_length=64)


class ClubShirtAction(Reasoned):
    action: Literal["order", "stop", "resume", "size"]
    size: str | None = Field(None, max_length=12)


@router.get("/club-shirts")
async def club_shirt_list(me: dict = Depends(require_area("finance"))):
    """Die Vereins-T-Shirts mit Stand, dazu Schalter, Produkt und Größen."""
    return await club_shirts.admin_list(get_db())


@router.patch("/club-shirts/config")
async def club_shirt_config(body: ClubShirtConfig, me: dict = Depends(require_area("finance"))):
    """Schalter (Standard aus, Einschalten mit Grund) und Shirt-Produkt. Einschalten bestellt nichts rückwirkend."""
    try:
        config = await club_shirts.update_config(get_db(), enabled=body.enabled, product_id=body.product_id, actor=me,
                                                 reason=body.reason)
    except (ShopError, LookupError) as exc:
        raise _refused(exc) from exc
    return {"config": config}


@router.post("/club-shirts/{shirt_id}/action")
async def club_shirt_action(shirt_id: str, body: ClubShirtAction, me: dict = Depends(require_area("finance"))):
    """Jetzt bestellen, stoppen, wieder aufnehmen oder Größe ändern - immer ins Protokoll."""
    try:
        shirt = await club_shirts.act(get_db(), shirt_id, body.action, actor=me, reason=body.reason, size=body.size)
    except (ShopError, LookupError) as exc:
        raise _refused(exc) from exc
    return {"shirt": shirt}
