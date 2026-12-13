"""Shop-Seiten (#1712): Liste und Produktseite für alle, die den Shop sehen dürfen - bei „Öffentlich“ auch Gäste.

Jede Route hängt am Shop-Zugang (``shop_access.require_shop_viewer``, je Stufe - ohne Zugang 404) und steht einzeln in
``CATALOG_SHOP_ROUTES`` (Regel 3 in ``scripts/check-code-patterns.py``). Nur lesend; welche Produkte und welcher Preis,
entscheidet ``services/shop_storefront.py`` aus der Mitgliedschaft - nie aus der Anfrage. Gedrosselt je Adresse.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse

from database import get_db
from services import shop_storefront
from services.rate_limit import enforce_rate_limit
from services.shop_access import NOT_FOUND, require_shop_viewer

router = APIRouter(prefix="/api/shop", tags=["shop"])

LIMIT = (120, 60)  # Anfragen je Minute und Adresse
IMAGE_LIMIT = (600, 60)  # Bilder je Minute und Adresse (#1710) - eine Seite lädt mehrere Breiten
IMAGE_HEADERS = {"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600",
                 "Content-Security-Policy": "default-src 'none'; sandbox", "Referrer-Policy": "no-referrer"}
BUSY = "Zu viele Anfragen an den Shop. Bitte warte noch {wait}."


async def _limit(request: Request) -> None:
    await enforce_rate_limit(request, "shop:catalog", LIMIT[0], LIMIT[1], message=BUSY)


@router.get("/products")
async def products(request: Request, viewer: dict | None = Depends(require_shop_viewer())):
    await _limit(request)
    return await shop_storefront.catalog(get_db(), viewer)


@router.get("/products/{slug}")
async def product(slug: str, request: Request, viewer: dict | None = Depends(require_shop_viewer())):
    await _limit(request)
    try:
        return await shop_storefront.product_page(get_db(), viewer, slug[:80])
    except LookupError as exc:
        raise HTTPException(404, NOT_FOUND) from exc


@router.get("/products/{slug}/images/{image_id}/{name}")
async def product_image(slug: str, image_id: str, name: str, request: Request,
                        viewer: dict | None = Depends(require_shop_viewer())):
    """Ein freigegebenes Produktbild (#1710) in einer Breite (``960.webp``) - nur, wenn die Person das Produkt sehen
    darf (sonst 404, wie die Produktseite)."""
    await enforce_rate_limit(request, "shop:catalog-image", IMAGE_LIMIT[0], IMAGE_LIMIT[1], message=BUSY)
    try:
        path = await shop_storefront.image_file(get_db(), viewer, slug[:80], image_id[:64], name[:16])
    except LookupError as exc:
        raise HTTPException(404, NOT_FOUND) from exc
    return FileResponse(path, media_type="image/webp", headers=IMAGE_HEADERS)
