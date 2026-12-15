"""Shop für Käufer (#1714): eigener Warenkorb, Kasse, Bestellen und die eigene Zusammenfassung.

Jede Route hängt an der Anmeldung (``get_current_user``, ohne Konto 401) **und** am Shop-Zugang
(``shop_access.require_shop_viewer``, je Stufe - ohne Zugang 404, der Shop verrät nicht, dass es ihn gibt). Einzeln
freigegeben in ``BUYER_SHOP_ROUTES`` (Regel 3 in ``scripts/check-code-patterns.py``).

Preise, Art des Kaufs und Personalisierung kommen nie aus der Anfrage, sondern aus ``shop_cart``/``shop_orders``.
Schreibende Routen sind je Konto gedrosselt und nehmen nur kleine Anfragen an (``body_limits``). Fehler sind feste
deutsche Sätze; Anschriften stehen nie im Log.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from auth import get_current_user
from database import get_db
from services import shop_buyer_mockups, shop_cart, shop_checkout, shop_gamertag, shop_storefront
from services.printful_client import PrintfulClient
from services.rate_limit import enforce_rate_limit
from services.shop_access import require_shop_viewer
from services.shop_common import ShopConflict, ShopError
from services.shop_fulfillment import FulfillmentError, FulfillmentTransient

router = APIRouter(prefix="/api/shop", tags=["shop"])

BODY_LIMIT_BYTES = 16 * 1024
BUSY = "Zu viele Anfragen an den Shop. Bitte warte noch {wait}."
# (Anfragen, Sekunden) je Konto; die Vorschau (#1712) rendert bei jedem Tippen nach einer kurzen Pause.
# Das Gamertag-Mockup (#1710) geht an Printful und teilt sich dort ein kleines Limit mit allen - daher knapp.
LIMITS = {"cart": (60, 60), "quote": (30, 60), "order": (10, 300), "preview": (40, 60), "mockup": (6, 300),
          "mockup_status": (60, 60)}
PNG_HEADERS = {"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store",
               "Content-Security-Policy": "default-src 'none'; sandbox", "Referrer-Policy": "no-referrer"}


def body_limits() -> dict:
    """Für ``services/body_limits.BodySizeLimit``: die schreibenden Käufer-Routen nehmen nur kleine Anfragen an."""
    def small() -> tuple[int, str]:
        return BODY_LIMIT_BYTES, "Anfrage zu groß (höchstens 16 KB)."

    return {"/api/shop/cart": small, "/api/shop/checkout/quote": small, "/api/shop/checkout/orders": small,
            "/api/shop/checkout/mockups": small}


class Line(BaseModel):
    model_config = {"extra": "forbid"}

    variant_id: str = Field(..., min_length=1, max_length=64)
    quantity: int = Field(..., ge=1, le=20)
    gamertag: str | None = Field(None, max_length=24)


class CartRequest(BaseModel):
    model_config = {"extra": "forbid"}

    items: list[Line] = Field(default_factory=list, max_length=20)


class Billing(BaseModel):
    model_config = {"extra": "forbid"}

    name: str = Field("", max_length=120)
    company: str = Field("", max_length=120)
    street: str = Field("", max_length=120)
    street2: str = Field("", max_length=120)
    zip: str = Field("", max_length=12)
    city: str = Field("", max_length=80)
    country: str = Field("AT", max_length=2)


class Shipping(BaseModel):
    model_config = {"extra": "forbid"}

    recipient: str = Field("", max_length=120)
    company: str = Field("", max_length=120)
    street: str = Field("", max_length=120)
    street2: str = Field("", max_length=120)
    zip: str = Field("", max_length=12)
    city: str = Field("", max_length=80)
    country: str = Field("AT", max_length=2)


class PreviewRequest(BaseModel):
    """Vorschau der Produktseite (#1712): Fläche, Farbe und der eigene Gamertag - die Nummer liest der Server."""
    model_config = {"extra": "forbid"}

    placement: str = Field(..., min_length=1, max_length=64)
    color: str = Field(..., min_length=1, max_length=60)
    gamertag: str | None = Field(None, max_length=40)


class QuoteRequest(BaseModel):
    model_config = {"extra": "forbid"}

    shipping_address: Shipping
    number_consent: list[int] = Field(default_factory=list, max_length=20)


class OrderRequest(BaseModel):
    model_config = {"extra": "forbid"}

    idempotency_key: str = Field(..., min_length=8, max_length=128)
    billing_address: Billing
    shipping_address: Shipping
    terms_version: str = Field(..., min_length=1, max_length=64)
    preview_confirmed: bool = False
    number_consent: list[int] = Field(default_factory=list, max_length=20)
    # Der Gesamtbetrag samt Versand, den die Kasse direkt vor dem Knopf gezeigt hat (§ 8 FAGG) - der Server vergleicht.
    expected_total_cents: int | None = Field(None, ge=0, le=10_000_000)


def _refused(exc: Exception) -> HTTPException:
    if isinstance(exc, LookupError):
        return HTTPException(404, "Nicht gefunden.")
    if isinstance(exc, ShopConflict):
        return HTTPException(409, str(exc))
    if isinstance(exc, PermissionError):
        return HTTPException(403, str(exc))
    if isinstance(exc, shop_gamertag.RenderBusy):
        return HTTPException(429, str(exc))
    if isinstance(exc, ShopError):
        return HTTPException(400, str(exc))
    if isinstance(exc, FulfillmentTransient):
        return HTTPException(503, "Der Druckdienst ist gerade nicht erreichbar. Bitte gleich noch einmal versuchen.")
    if isinstance(exc, FulfillmentError):
        return HTTPException(502, "Der Druckdienst konnte den Betrag gerade nicht schätzen.")
    return HTTPException(400, "Das hat nicht geklappt.")


async def _provider(db) -> PrintfulClient | None:
    """Mit Printful-Schlüssel schätzt Printful den Bruttobetrag (#2135); ohne gilt der Rückfall der Bestellung."""
    try:
        return await PrintfulClient.from_db(db)
    except FulfillmentError:
        return None


async def _limit(request: Request, me: dict, bucket: str) -> None:
    limit, window = LIMITS[bucket]
    await enforce_rate_limit(request, f"shop:buyer:{bucket}", limit, window, subject=me["id"], message=BUSY)


@router.get("/cart")
async def get_cart(me: dict = Depends(get_current_user), _viewer=Depends(require_shop_viewer())):
    return await shop_cart.view(get_db(), me)


@router.put("/cart")
async def put_cart(body: CartRequest, request: Request, me: dict = Depends(get_current_user),
                   _viewer=Depends(require_shop_viewer())):
    await _limit(request, me, "cart")
    try:
        return await shop_cart.save(get_db(), me, [line.model_dump() for line in body.items])
    except (ShopError, LookupError) as exc:
        raise _refused(exc) from exc


@router.get("/checkout")
async def checkout(key: str | None = Query(None, max_length=128), me: dict = Depends(get_current_user),
                   _viewer=Depends(require_shop_viewer())):
    """Mit ``key`` (Schlüssel eines laufenden Versuchs nach einem Reload) dazu die Bestellung, falls es sie schon gibt."""
    return await shop_checkout.overview(get_db(), me, idempotency_key=key)


@router.post("/checkout/quote")
async def checkout_quote(body: QuoteRequest, request: Request, me: dict = Depends(get_current_user),
                         _viewer=Depends(require_shop_viewer())):
    await _limit(request, me, "quote")
    db = get_db()
    try:
        return await shop_checkout.quote(db, me, shipping_address=body.shipping_address.model_dump(),
                                         number_consent=body.number_consent, provider=await _provider(db))
    except (ShopError, LookupError, FulfillmentError) as exc:
        raise _refused(exc) from exc


@router.post("/checkout/orders")
async def checkout_order(body: OrderRequest, request: Request, me: dict = Depends(get_current_user),
                         _viewer=Depends(require_shop_viewer())):
    await _limit(request, me, "order")
    db = get_db()
    try:
        order, created = await shop_checkout.place(
            db, me, idempotency_key=body.idempotency_key, billing_address=body.billing_address.model_dump(),
            shipping_address=body.shipping_address.model_dump(), terms_version=body.terms_version,
            expected_total_cents=body.expected_total_cents, preview_confirmed=body.preview_confirmed, number_consent=body.number_consent,
            provider=await _provider(db))
    except (ShopError, LookupError, FulfillmentError) as exc:
        raise _refused(exc) from exc
    return {"order": order, "created": created}


@router.get("/checkout/mockups")
async def checkout_mockups(request: Request, me: dict = Depends(get_current_user), _viewer=Depends(require_shop_viewer())):
    """Stand der Gamertag-Mockups der Kasse (#1710) - die Kasse fragt nach, bis alle fertig sind."""
    await _limit(request, me, "mockup_status")
    db = get_db()
    cart = await shop_cart.view(db, me)
    return await shop_buyer_mockups.status(db, me, cart["items"])


@router.post("/checkout/mockups")
async def request_checkout_mockups(request: Request, me: dict = Depends(get_current_user),
                                   _viewer=Depends(require_shop_viewer())):
    """Gamertag-Mockups für den eigenen Warenkorb anfordern (#1710) - je Konto gedrosselt, höchstens
    ``OPEN_PER_BUYER`` offen. Die Positionen kommen aus dem Warenkorb, nie aus der Anfrage."""
    await _limit(request, me, "mockup")
    db = get_db()
    cart = await shop_cart.view(db, me)
    try:
        return await shop_buyer_mockups.request(db, me, cart["items"])
    except ShopError as exc:
        raise HTTPException(429, str(exc)) from exc


@router.get("/checkout/mockups/{mockup_id}/{view}/{name}")
async def checkout_mockup_file(mockup_id: str, view: str, name: str, me: dict = Depends(get_current_user),
                               _viewer=Depends(require_shop_viewer())):
    """Ein Bild des eigenen Gamertag-Mockups - fremde und unbekannte sind 404, nie zwischengespeichert."""
    path = await shop_buyer_mockups.file_for(get_db(), me, mockup_id[:64], view[:40], name[:16])
    if path is None:
        raise HTTPException(404, "Nicht gefunden.")
    return FileResponse(path, media_type="image/webp", headers=PNG_HEADERS)


@router.get("/orders/mine/{order_id}")
async def my_order(order_id: str, me: dict = Depends(get_current_user), _viewer=Depends(require_shop_viewer())):
    try:
        return await shop_checkout.own_order(get_db(), me, order_id[:64])
    except LookupError as exc:
        raise _refused(exc) from exc


@router.post("/products/{slug}/preview")
async def product_preview(slug: str, body: PreviewRequest, request: Request, me: dict = Depends(get_current_user),
                          _viewer=Depends(require_shop_viewer())):
    """Das Druckbild einer Fläche mit dem eigenen Gamertag (#1712) - als PNG, nichts wird abgelegt. Nur Mitglieder
    (sonst 403), je Konto gedrosselt. Der Gamertag steht im Rumpf, nie in der Adresse (Zugriffslog)."""
    await _limit(request, me, "preview")
    try:
        payload = await shop_storefront.preview(get_db(), me, slug[:80], placement=body.placement, color=body.color,
                                                gamertag=body.gamertag)
    except (ShopError, LookupError, PermissionError) as exc:
        raise _refused(exc) from exc
    return Response(payload, media_type="image/png", headers=PNG_HEADERS)
