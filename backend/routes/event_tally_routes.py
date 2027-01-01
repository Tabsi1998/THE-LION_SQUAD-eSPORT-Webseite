"""Getränke-Strichliste am Event (#2616, Stufe 1).

- ``GET  /api/events/{event}/tally`` - Getränke und die eigene Liste mit Summe (die Event-Seite bekommt dasselbe in ``tally``).
- ``POST /api/events/{event}/tally/marks`` und ``.../marks/{mark}/revoke`` - am Handy: eigener Strich, eigenes Zurücknehmen.
- ``POST /api/events/{event}/tally/payments`` und ``.../payments/{zahlung}/revoke`` - am Handy: eigenes Geld eintragen, das in
  die Kassa gekommen ist (auf Vertrauen). Am Terminal dasselbe unter ``.../tally/terminal/payments``.
- ``/api/events/{event}/tally/terminal...?key=`` - das Terminal vor Ort mit seinem Zugang (nur Freigabe ``tally``):
  im Zeitfenster Namen und Getränke lesen, Strich setzen, eigene Striche kurz danach zurücknehmen. Sonst nichts.
- ``/api/admin/events/{event}/tally...`` - an/aus, Getränke, Korrekturen, Abschluss, Terminals: Turnierleitung. Das Bild
  eines Getränks kommt aus Dolibarr (beim Hinzufügen, „neu übernehmen“) oder bei eigenen Einträgen über
  ``.../drinks/{drink}/image`` (#2634).
  Barverkauf in Dolibarr (#2633): ``.../tally/sale`` - nur Finanzen, ein Beleg je Event (``services/event_tally_sale.py``).
  Abrechnen (#3328): ``.../tally/settlement`` - nur Finanzen: Offenes wird Rechnung oder geht wie Guthaben auf die nächste Liste
  (``services/event_tally_settle.py``). Alle Getränkekonten und die Grenze: ``/api/admin/tallies/accounts``.
  Freier Betrag, Guthaben und Auszahlung: ``.../tally/guests/{gast}/payments`` - wie „bezahlt“. Gäste ohne Anmeldung
  aufnehmen: ``POST .../tally/guests`` - Turnierleitung.
  Ansehen, „bezahlt“ und CSV: Turnierleitung oder Finanzen (der Kassier). Überblick für die Kasse: ``/api/admin/tallies``.
  Statistik (#2633, Teil 2): ``.../tally/stats`` (je Person und Getränk, je Stunde, Verbrauch) und ``/api/admin/tallies/stats``
  (Vergleich zwischen Events), je mit CSV - nur Finanzen, die Turnierleitung sieht sie nicht (``services/event_tally_stats.py``).
- Bestand aus dem Dolibarr-Lager (#2655): ``.../tally/warehouses`` und ``.../tally/warehouse`` (Lager wählen,
  Turnierleitung), ``.../tally/stock/refresh`` und ``.../tally/stock/resend`` (Bestand neu lesen, fehlgeschlagene Buchungen
  erneut senden - auch die Kasse). Gebucht wird im Job ``event_tally_stock``, nie während eines Tipps.

Logik in ``services/event_tally.py``.
"""
from __future__ import annotations

import hashlib
import re
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field, StrictFloat, StrictInt, StrictStr

from auth import get_current_user, get_optional_user, require_admin, require_area
from database import get_db
from routes.event_poll_routes import _event, _visible_event
from services import event_tally, event_tally_sale, event_tally_settle, event_tally_stats
from services.access_links import touch_access_link, validate_access_link
from services.permissions import area_refusal
from services.rate_limit import enforce_rate_limit, get_client_ip

router = APIRouter(prefix="/api/events", tags=["events"])
admin_router = APIRouter(prefix="/api/admin/events", tags=["events"])
overview_router = APIRouter(prefix="/api/admin/tallies", tags=["events"])

# Großzügig wie bei den TV-Tafeln: ein Terminal lädt die Namen alle 30 s nach und tippt am Abend ein paar hundert Mal.
RATE_LIMIT = 300
RATE_WINDOW_SECONDS = 60
RATE_MESSAGE = "Zu viele Abrufe an diesem Terminal. Bitte warte noch {wait}."
TERMINAL_INVALID = "Dieser Terminal-Zugang gilt nicht (mehr). In der Verwaltung beim Event unter „Getränke-Strichliste“ einen neuen anlegen."


def require_cashier():
    """Ansehen, „bezahlt“ und CSV: die Turnierleitung vor Ort oder Finanzen (der Kassier) - beide mit Zwei-Faktor."""
    return require_area("tournaments", "finance")


# Ein Preis ist Text („3,50“) oder eine Zahl - nie ein Wahrheitswert (true würde sonst 1 €).
Price = StrictStr | StrictInt | StrictFloat | None


class MarkIn(BaseModel):
    drink_id: str = Field(min_length=1, max_length=64)
    # Je Tipp eine Kennung von der Seite: ein Doppeltipp oder eine wiederholte Anfrage setzt keinen zweiten Strich.
    tap_id: str | None = Field(default=None, max_length=64)
    guest_key: str | None = Field(default=None, max_length=140)


class TerminalMarkIn(BaseModel):
    # Die Kennung, die das Terminal bekommen hat (``r:<Anmeldung>``) - nie ein Konto.
    guest_key: str = Field(min_length=3, max_length=140)
    drink_id: str = Field(min_length=1, max_length=64)
    tap_id: str | None = Field(default=None, max_length=64)


class EnabledIn(BaseModel):
    enabled: bool


class DrinkIn(BaseModel):
    product_id: int | None = Field(default=None, ge=1, le=10**9)
    name: str | None = Field(default=None, max_length=200)
    price: Price = Field(default=None)


class DrinkUpdate(BaseModel):
    active: bool | None = None
    refresh: bool = False
    name: str | None = Field(default=None, max_length=200)
    price: Price = Field(default=None)


class AdminMarkIn(BaseModel):
    drink_id: str = Field(min_length=1, max_length=64)
    reason: str = Field(default="", max_length=400)
    tap_id: str | None = Field(default=None, max_length=64)


class RevokeIn(BaseModel):
    reason: str = Field(default="", max_length=400)


class PaidIn(BaseModel):
    paid: bool
    # Der Betrag, den die Verwaltung beim Abhaken gesehen hat - kommt inzwischen ein Strich dazu, bleibt der Rest offen.
    amount_cents: int | None = Field(default=None, ge=0, le=10**8)


class CashIn(BaseModel):
    # Bar in die Kassa („in“, auch mehr als offen: Guthaben) oder Guthaben zurück an den Gast („out“).
    direction: Literal["in", "out"] = "in"
    cents: StrictInt = Field(ge=1, le=10**8)
    tap_id: str | None = Field(default=None, max_length=64)


class SelfCashIn(BaseModel):
    # Geld, das die Person selbst in die Kassa geworfen hat - nur hinein, nie heraus.
    cents: StrictInt = Field(ge=1, le=10**8)
    tap_id: str | None = Field(default=None, max_length=64)


class TerminalCashIn(SelfCashIn):
    guest_key: str = Field(min_length=3, max_length=140)


class TerminalCashRevokeIn(BaseModel):
    guest_key: str = Field(min_length=3, max_length=140)


class DoorGuestIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class SettleIn(BaseModel):
    # Was die Kasse in der Vorschau gesehen hat - hat sich etwas geändert, passiert nichts.
    token: str = Field(min_length=8, max_length=64)


class TerminalIn(BaseModel):
    label: str = Field(default="", max_length=120)


def _raise(exc: event_tally.TallyError) -> None:
    raise HTTPException(status_code=exc.status, detail=exc.detail) from exc


async def _can_manage(me: dict) -> bool:
    return await area_refusal(me, ("tournaments",)) is None


# ---------------------------------------------------------------- Am Handy

@router.get("/{event_id}/tally")
async def get_tally(event_id: str, access: str | None = None, user: dict | None = Depends(get_optional_user)):
    event, _link = await _visible_event(event_id, user, access)
    return await event_tally.public_view(get_db(), event, user) or {"enabled": False}


@router.post("/{event_id}/tally/marks")
async def add_own_mark(event_id: str, body: MarkIn, access: str | None = None, me: dict = Depends(get_current_user)):
    event, _link = await _visible_event(event_id, me, access)
    try:
        return await event_tally.mark_self(get_db(), event, me, body.drink_id, body.tap_id, body.guest_key)
    except event_tally.TallyError as exc:
        _raise(exc)


@router.post("/{event_id}/tally/marks/{mark_id}/revoke")
async def revoke_own_mark(event_id: str, mark_id: str, access: str | None = None, me: dict = Depends(get_current_user)):
    event, _link = await _visible_event(event_id, me, access)
    try:
        return await event_tally.revoke_self(get_db(), event, me, mark_id)
    except event_tally.TallyError as exc:
        _raise(exc)


@router.post("/{event_id}/tally/payments")
async def add_own_payment(event_id: str, body: SelfCashIn, access: str | None = None, me: dict = Depends(get_current_user)):
    """Selbst einzahlen, auf Vertrauen: passend oder mehr (Guthaben)."""
    event, _link = await _visible_event(event_id, me, access)
    try:
        return await event_tally.pay_self(get_db(), event, me, cents=body.cents, tap_id=body.tap_id)
    except event_tally.TallyError as exc:
        _raise(exc)


@router.post("/{event_id}/tally/payments/{payment_id}/revoke")
async def revoke_own_payment(event_id: str, payment_id: str, access: str | None = None, me: dict = Depends(get_current_user)):
    event, _link = await _visible_event(event_id, me, access)
    try:
        return await event_tally.revoke_payment_self(get_db(), event, me, payment_id)
    except event_tally.TallyError as exc:
        _raise(exc)


# ---------------------------------------------------------------- Terminal

def _key_subject(key: str) -> str:
    """Der Zähler je Zugang nennt den Zugang nie - nur einen eigenen Hash davon."""
    return hashlib.sha256(f"tally-terminal:{key}".encode("utf-8")).hexdigest()[:32]


async def _terminal(request: Request, event_id: str, key: str | None) -> tuple[dict, dict]:
    """Event und Zugang des Terminals. Unbekanntes Event, fremder, widerrufener oder falscher Zugang sehen gleich aus (403).
    Wie bei den TV-Tafeln zählt nur der Zugang - auch für Angemeldete. Wann Striche gehen, sagt das Zeitfenster."""
    await enforce_rate_limit(request, "tally_terminal_address", RATE_LIMIT, RATE_WINDOW_SECONDS, subject=get_client_ip(request),
                             message=RATE_MESSAGE)
    if key:
        await enforce_rate_limit(request, "tally_terminal_key", RATE_LIMIT, RATE_WINDOW_SECONDS, subject=_key_subject(key),
                                 message=RATE_MESSAGE)
    db = get_db()
    event = await db.events.find_one({"id": event_id}, {"_id": 0})
    link = await validate_access_link(db, key, "event", event["id"], None, event_tally.TERMINAL_GRANT) if event and key else None
    if not link:
        raise HTTPException(status_code=403, detail=TERMINAL_INVALID)
    await touch_access_link(db, link)
    return event, link


@router.get("/{event_id}/tally/terminal")
async def terminal_view(event_id: str, request: Request, key: str | None = None):
    event, _link = await _terminal(request, event_id, key)
    try:
        return await event_tally.terminal_view(get_db(), event)
    except event_tally.TallyError as exc:
        _raise(exc)


@router.get("/{event_id}/tally/terminal/guests/{guest_key}")
async def terminal_guest(event_id: str, guest_key: str, request: Request, key: str | None = None):
    event, link = await _terminal(request, event_id, key)
    try:
        return await event_tally.terminal_guest(get_db(), event, link, guest_key)
    except event_tally.TallyError as exc:
        _raise(exc)


@router.post("/{event_id}/tally/terminal/marks")
async def terminal_mark(event_id: str, body: TerminalMarkIn, request: Request, key: str | None = None):
    event, link = await _terminal(request, event_id, key)
    try:
        return await event_tally.mark_terminal(get_db(), event, link, body.guest_key, body.drink_id, body.tap_id)
    except event_tally.TallyError as exc:
        _raise(exc)


@router.post("/{event_id}/tally/terminal/marks/{mark_id}/revoke")
async def terminal_revoke(event_id: str, mark_id: str, request: Request, key: str | None = None):
    event, link = await _terminal(request, event_id, key)
    try:
        return await event_tally.revoke_terminal(get_db(), event, link, mark_id)
    except event_tally.TallyError as exc:
        _raise(exc)


@router.get("/{event_id}/tally/terminal/guests/{guest_key}/cash")
async def terminal_cash(event_id: str, guest_key: str, request: Request, key: str | None = None):
    event, link = await _terminal(request, event_id, key)
    try:
        return await event_tally.terminal_cash(get_db(), event, link, guest_key)
    except event_tally.TallyError as exc:
        _raise(exc)


@router.post("/{event_id}/tally/terminal/payments")
async def terminal_pay(event_id: str, body: TerminalCashIn, request: Request, key: str | None = None):
    event, link = await _terminal(request, event_id, key)
    try:
        return await event_tally.pay_terminal(get_db(), event, link, body.guest_key, cents=body.cents, tap_id=body.tap_id)
    except event_tally.TallyError as exc:
        _raise(exc)


@router.post("/{event_id}/tally/terminal/payments/{payment_id}/revoke")
async def terminal_pay_revoke(event_id: str, payment_id: str, body: TerminalCashRevokeIn, request: Request, key: str | None = None):
    event, link = await _terminal(request, event_id, key)
    try:
        return await event_tally.revoke_payment_terminal(get_db(), event, link, body.guest_key, payment_id)
    except event_tally.TallyError as exc:
        _raise(exc)


# ---------------------------------------------------------------- Verwaltung

@overview_router.get("")
async def admin_tally_overview(me: dict = Depends(require_cashier())):
    """Die Events mit Strichliste und ihre Summen - der Einstieg für die Kasse."""
    return {"events": await event_tally.tally_overview(get_db()), "can_manage": await _can_manage(me),
            "can_see_stats": await area_refusal(me, ("finance",)) is None}


def _csv(text: str, name: str) -> Response:
    # Mit BOM, damit eine Tabellenkalkulation die Umlaute richtig liest.
    return Response(content="\ufeff" + text, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "private, no-store"})


def _slug(event: dict) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", str(event.get("slug") or event["id"]).lower()).strip("-") or "event"


class InvoiceFromIn(BaseModel):
    invoice_from_cents: StrictInt = Field(ge=1, le=event_tally_settle.INVOICE_FROM_MAX)


@overview_router.get("/accounts")
async def admin_tally_accounts(me: dict = Depends(require_area("finance"))):
    """Alle Getränkekonten mit Stand (#3328) und ab wann Offenes eine Rechnung wird - nur die Kasse."""
    return await event_tally_settle.accounts_view(get_db())


@overview_router.put("/accounts")
async def admin_tally_invoice_from(body: InvoiceFromIn, me: dict = Depends(require_area("finance"))):
    await event_tally_settle.set_invoice_from(get_db(), me, body.invoice_from_cents)
    return await event_tally_settle.accounts_view(get_db())


@overview_router.get("/stats")
async def admin_tally_compare(me: dict = Depends(require_area("finance"))):
    """Statistik (#2633): die Events mit Strichliste im Vergleich - nur die Kasse."""
    return await event_tally_stats.compare(get_db())


@overview_router.get("/stats/export")
async def admin_tally_compare_export(me: dict = Depends(require_area("finance"))):
    return _csv(await event_tally_stats.export_compare_csv(get_db(), me), "strichlisten-vergleich.csv")


@admin_router.get("/{event_id}/tally/stats")
async def admin_tally_stats(event_id: str, me: dict = Depends(require_area("finance"))):
    """Statistik eines Events (#2633): je Person und Getränk, je Stunde, Verbrauch - nur die Kasse."""
    return await event_tally_stats.event_stats(get_db(), await _event(event_id))


@admin_router.get("/{event_id}/tally/stats/export")
async def admin_tally_stats_export(event_id: str, view: str = "people", me: dict = Depends(require_area("finance"))):
    event = await _event(event_id)
    try:
        text = await event_tally_stats.export_csv(get_db(), event, me, view=view)
    except event_tally.TallyError as exc:
        _raise(exc)
    return _csv(text, f"strichliste-{_slug(event)}-statistik-{view}.csv")


@admin_router.get("/{event_id}/tally")
async def admin_tally(event_id: str, me: dict = Depends(require_cashier())):
    event = await _event(event_id)
    view = await event_tally.admin_view(get_db(), event, can_manage=await _can_manage(me))
    view["event"] = {"id": event["id"], "slug": event.get("slug"), "name": event.get("name") or ""}
    # Der Barverkauf in Dolibarr (#2633) ist nur für die Kasse.
    view["can_book"] = await area_refusal(me, ("finance",)) is None
    return view


@admin_router.put("/{event_id}/tally")
async def admin_set_enabled(event_id: str, body: EnabledIn, me: dict = Depends(require_admin())):
    return await event_tally.set_enabled(get_db(), await _event(event_id), me, body.enabled)


@admin_router.get("/{event_id}/tally/products")
async def admin_products(event_id: str, me: dict = Depends(require_admin())):
    await _event(event_id)
    return await event_tally.dolibarr_products(get_db())


class WarehouseIn(BaseModel):
    # ``None`` wählt das Lager ab: die Strichliste zählt dann ohne Bestand (#2655).
    warehouse_id: StrictInt | None = Field(default=None, ge=1, le=10**9)


async def _with_event(view: dict, event: dict) -> dict:
    view["event"] = {"id": event["id"], "slug": event.get("slug"), "name": event.get("name") or ""}
    return view


@admin_router.get("/{event_id}/tally/warehouses")
async def admin_warehouses(event_id: str, me: dict = Depends(require_admin())):
    """Die Lager aus dem Dolibarr des Vereins (#2655) - für die Auswahl in der Verwaltung."""
    await _event(event_id)
    return await event_tally.warehouses(get_db())


@admin_router.put("/{event_id}/tally/warehouse")
async def admin_set_warehouse(event_id: str, body: WarehouseIn, me: dict = Depends(require_admin())):
    event = await _event(event_id)
    try:
        return await _with_event(await event_tally.set_warehouse(get_db(), event, me, body.warehouse_id, can_manage=await _can_manage(me)), event)
    except event_tally.TallyError as exc:
        _raise(exc)


@admin_router.post("/{event_id}/tally/stock/refresh")
async def admin_refresh_stock(event_id: str, me: dict = Depends(require_cashier())):
    """„Bestand neu lesen“ - auch für die Kasse."""
    event = await _event(event_id)
    return await _with_event(await event_tally.refresh_stock(get_db(), event, can_manage=await _can_manage(me)), event)


@admin_router.post("/{event_id}/tally/stock/resend")
async def admin_resend_stock(event_id: str, me: dict = Depends(require_cashier())):
    """„Erneut senden“ für fehlgeschlagene Lagerbuchungen - auch für die Kasse."""
    event = await _event(event_id)
    return await _with_event(await event_tally.resend_stock(get_db(), event, me, can_manage=await _can_manage(me)), event)


@admin_router.post("/{event_id}/tally/drinks")
async def admin_add_drink(event_id: str, body: DrinkIn, me: dict = Depends(require_admin())):
    try:
        return await event_tally.add_drink(get_db(), await _event(event_id), me, body.model_dump())
    except event_tally.TallyError as exc:
        _raise(exc)


@admin_router.patch("/{event_id}/tally/drinks/{drink_id}")
async def admin_update_drink(event_id: str, drink_id: str, body: DrinkUpdate, me: dict = Depends(require_admin())):
    try:
        return await event_tally.update_drink(get_db(), await _event(event_id), me, drink_id, body.model_dump())
    except event_tally.TallyError as exc:
        _raise(exc)


@admin_router.post("/{event_id}/tally/drinks/{drink_id}/image")
async def admin_drink_image(event_id: str, drink_id: str, request: Request, file: UploadFile = File(...), me: dict = Depends(require_admin())):
    """Bild eines eigenen Eintrags (#2634): PNG oder WebP, höchstens 1 MB - dieselbe Prüfung wie aus Dolibarr."""
    from services.image_upload import ADMIN_UPLOAD_RATE_LIMIT, ADMIN_UPLOAD_RATE_WINDOW_SECONDS

    await enforce_rate_limit(request, "uploads:tally:admin", limit=ADMIN_UPLOAD_RATE_LIMIT,
                             window_seconds=ADMIN_UPLOAD_RATE_WINDOW_SECONDS, subject=me["id"])
    try:
        return await event_tally.set_drink_image(get_db(), await _event(event_id), me, drink_id, file)
    except event_tally.TallyError as exc:
        _raise(exc)


@admin_router.delete("/{event_id}/tally/drinks/{drink_id}/image")
async def admin_remove_drink_image(event_id: str, drink_id: str, me: dict = Depends(require_admin())):
    try:
        return await event_tally.set_drink_image(get_db(), await _event(event_id), me, drink_id, None)
    except event_tally.TallyError as exc:
        _raise(exc)


@admin_router.delete("/{event_id}/tally/drinks/{drink_id}")
async def admin_remove_drink(event_id: str, drink_id: str, me: dict = Depends(require_admin())):
    try:
        return await event_tally.remove_drink(get_db(), await _event(event_id), me, drink_id)
    except event_tally.TallyError as exc:
        _raise(exc)


@admin_router.get("/{event_id}/tally/guests/{guest_key}/marks")
async def admin_guest_marks(event_id: str, guest_key: str, me: dict = Depends(require_cashier())):
    try:
        return await event_tally.admin_guest_marks(get_db(), await _event(event_id), guest_key)
    except event_tally.TallyError as exc:
        _raise(exc)


@admin_router.post("/{event_id}/tally/guests/{guest_key}/marks")
async def admin_add_mark(event_id: str, guest_key: str, body: AdminMarkIn, me: dict = Depends(require_admin())):
    try:
        return await event_tally.admin_add_mark(get_db(), await _event(event_id), me, guest_key, body.drink_id, body.reason, body.tap_id)
    except event_tally.TallyError as exc:
        _raise(exc)


@admin_router.post("/{event_id}/tally/marks/{mark_id}/revoke")
async def admin_revoke_mark(event_id: str, mark_id: str, body: RevokeIn, me: dict = Depends(require_admin())):
    try:
        return await event_tally.admin_revoke_mark(get_db(), await _event(event_id), me, mark_id, body.reason)
    except event_tally.TallyError as exc:
        _raise(exc)


@admin_router.put("/{event_id}/tally/guests/{guest_key}/paid")
async def admin_set_paid(event_id: str, guest_key: str, body: PaidIn, me: dict = Depends(require_cashier())):
    try:
        return await event_tally.set_paid(get_db(), await _event(event_id), me, guest_key, paid=body.paid, amount_cents=body.amount_cents)
    except event_tally.TallyError as exc:
        _raise(exc)


@admin_router.post("/{event_id}/tally/guests/{guest_key}/payments")
async def admin_book_cash(event_id: str, guest_key: str, body: CashIn, me: dict = Depends(require_cashier())):
    """Freier Betrag: zwischendurch zahlen, Guthaben anlegen (``in``) oder Guthaben auszahlen (``out``)."""
    book = event_tally.pay_in if body.direction == "in" else event_tally.pay_out
    try:
        return await book(get_db(), await _event(event_id), me, guest_key, cents=body.cents, tap_id=body.tap_id)
    except event_tally.TallyError as exc:
        _raise(exc)


@admin_router.post("/{event_id}/tally/guests")
async def admin_add_door_guest(event_id: str, body: DoorGuestIn, me: dict = Depends(require_admin())):
    """Jemand kommt ohne Anmeldung dazu - dasselbe Recht wie „Person an der Tür hinzufügen“ in der Event-Leitung."""
    try:
        return await event_tally.add_door_guest(get_db(), await _event(event_id), me, body.name)
    except event_tally.TallyError as exc:
        _raise(exc)


@admin_router.post("/{event_id}/tally/guests/{guest_key}/payments/{payment_id}/revoke")
async def admin_revoke_payment(event_id: str, guest_key: str, payment_id: str, body: RevokeIn, me: dict = Depends(require_cashier())):
    try:
        return await event_tally.revoke_payment(get_db(), await _event(event_id), me, guest_key, payment_id, body.reason)
    except event_tally.TallyError as exc:
        _raise(exc)


class SaleIn(BaseModel):
    account_id: StrictInt = Field(ge=1, le=10**9)
    # Der Betrag, den die Kasse gesehen hat - hat er sich geändert, wird nichts gebucht.
    amount_cents: StrictInt = Field(ge=1, le=10**9)


@admin_router.get("/{event_id}/tally/sale")
async def admin_sale(event_id: str, me: dict = Depends(require_area("finance"))):
    """Barverkauf in Dolibarr (#2633): was gebucht würde bzw. gebucht ist - nur die Kasse."""
    return await event_tally_sale.preview(get_db(), await _event(event_id))


@admin_router.post("/{event_id}/tally/sale")
async def admin_book_sale(event_id: str, body: SaleIn, me: dict = Depends(require_area("finance"))):
    try:
        return await event_tally_sale.book(get_db(), await _event(event_id), me, account_id=body.account_id,
                                           amount_cents=body.amount_cents)
    except event_tally.TallyError as exc:
        _raise(exc)


@admin_router.get("/{event_id}/tally/settlement")
async def admin_settlement(event_id: str, me: dict = Depends(require_area("finance"))):
    """Abrechnen (#3328): was je Person passieren würde."""
    return await event_tally_settle.preview(get_db(), await _event(event_id))


@admin_router.post("/{event_id}/tally/settlement")
async def admin_settle(event_id: str, body: SettleIn, me: dict = Depends(require_area("finance"))):
    try:
        return await event_tally_settle.settle(get_db(), await _event(event_id), me, body.token)
    except event_tally.TallyError as exc:
        _raise(exc)


@admin_router.post("/{event_id}/tally/close")
async def admin_close(event_id: str, me: dict = Depends(require_admin())):
    try:
        return await event_tally.close(get_db(), await _event(event_id), me)
    except event_tally.TallyError as exc:
        _raise(exc)


@admin_router.post("/{event_id}/tally/reopen")
async def admin_reopen(event_id: str, me: dict = Depends(require_admin())):
    return await event_tally.reopen(get_db(), await _event(event_id), me)


@admin_router.get("/{event_id}/tally/export")
async def admin_export(event_id: str, view: str = "people", me: dict = Depends(require_cashier())):
    event = await _event(event_id)
    try:
        text = await event_tally.export_csv(get_db(), event, me, view=view)
    except event_tally.TallyError as exc:
        _raise(exc)
    slug = re.sub(r"[^a-z0-9-]+", "-", str(event.get("slug") or event["id"]).lower()).strip("-") or "event"
    name = f"strichliste-{slug}{'-striche' if view == 'marks' else ''}.csv"
    # Mit BOM, damit eine Tabellenkalkulation die Umlaute richtig liest.
    return Response(content="﻿" + text, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "private, no-store"})


@admin_router.get("/{event_id}/tally/terminals")
async def admin_terminals(event_id: str, me: dict = Depends(require_admin())):
    return await event_tally.list_terminals(get_db(), await _event(event_id))


@admin_router.post("/{event_id}/tally/terminals")
async def admin_create_terminal(event_id: str, body: TerminalIn, me: dict = Depends(require_admin())):
    try:
        return await event_tally.create_terminal(get_db(), await _event(event_id), me, body.label)
    except event_tally.TallyError as exc:
        _raise(exc)


@admin_router.delete("/{event_id}/tally/terminals/{link_id}")
async def admin_revoke_terminal(event_id: str, link_id: str, me: dict = Depends(require_admin())):
    try:
        return await event_tally.revoke_terminal_link(get_db(), await _event(event_id), me, link_id)
    except event_tally.TallyError as exc:
        _raise(exc)
