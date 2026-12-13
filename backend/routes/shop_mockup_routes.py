"""Mockups im Shop-Admin (#1710) - Verwaltung → Finanzen → Shop → Produkte.

Nur der Bereich „Finanzen“ mit Zwei-Faktor (``require_area("finance")``, Regel 3 in ``scripts/check-code-patterns.py``).
„Mockups erzeugen“ legt Aufträge in die Warteschlange (``services/shop_mockups.py``) und steht im Protokoll
(``shop.product.mockups``); geschickt werden sie vom Job ``shop_mockups``, gedrosselt. Printful wird hier nie direkt
gerufen.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from auth import require_area
from database import get_db
from services import shop_mockups
from services.shop_common import ShopError

router = APIRouter(prefix="/api/admin/shop", tags=["shop"])

IMAGE_HEADERS = {"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=300",
                 "Content-Security-Policy": "default-src 'none'; sandbox", "Referrer-Policy": "no-referrer"}


class MockupRequest(BaseModel):
    model_config = {"extra": "forbid"}

    colors: list[str] | None = Field(None, max_length=40)
    force: bool = False
    reason: str = Field("", max_length=500)


@router.get("/products/{product_id}/mockups")
async def mockups(product_id: str, _me: dict = Depends(require_area("finance"))):
    """Stand der Mockups je Farbe, die letzten Aufträge und die aktuellen Bilder."""
    try:
        return await shop_mockups.overview(get_db(), product_id[:64])
    except LookupError as exc:
        raise HTTPException(404, "Produkt nicht gefunden.") from exc


@router.post("/products/{product_id}/mockups")
async def request_mockups(product_id: str, body: MockupRequest, me: dict = Depends(require_area("finance"))):
    """„Mockups erzeugen“: je angebotener Farbe (oder nur ``colors``) ein Auftrag - ohne ``force`` nur, wo keines
    aktuell ist."""
    db = get_db()
    try:
        result = await shop_mockups.enqueue(db, product_id[:64], actor_id=me["id"], colors=body.colors,
                                            force=body.force, reason=body.reason)
    except LookupError as exc:
        raise HTTPException(404, "Produkt nicht gefunden.") from exc
    except ShopError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {**await shop_mockups.overview(db, product_id[:64]), "result": result}


@router.get("/products/{product_id}/images/{image_id}/{name}")
async def image(product_id: str, image_id: str, name: str, _me: dict = Depends(require_area("finance"))):
    """Ein Bild des Produkts in einer Breite (``960.webp``) - auch nicht freigegebene."""
    path = await shop_mockups.admin_file(get_db(), product_id[:64], image_id, name)
    if path is None:
        raise HTTPException(404, "Bild nicht gefunden.")
    return FileResponse(path, media_type="image/webp", headers=IMAGE_HEADERS)
