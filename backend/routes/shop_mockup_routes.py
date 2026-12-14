"""Mockups und Galerie im Shop-Admin (#1710) - Verwaltung → Finanzen → Shop → Produkte.

Nur der Bereich „Finanzen“ mit Zwei-Faktor (``require_area("finance")``, Regel 3 in ``scripts/check-code-patterns.py``).
„Mockups erzeugen“ legt Aufträge in die Warteschlange (``services/shop_mockups.py``) und steht im Protokoll
(``shop.product.mockups``); geschickt werden sie vom Job ``shop_mockups``, gedrosselt. Printful wird hier nie direkt
gerufen. Die Galerie (``services/shop_gallery.py``): eigene Fotos hochladen, Alt-Text, Farbe, Ansicht, Freigabe,
Reihenfolge, Titelbild, Löschen - alles im Protokoll (``shop.product.images``). Jede Antwort ist die volle Übersicht.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from auth import require_area
from database import get_db
from services import shop_gallery, shop_mockups
from services.image_upload import _read_upload_limited
from services.shop_common import ShopConflict, ShopError

router = APIRouter(prefix="/api/admin/shop", tags=["shop"])

IMAGE_HEADERS = {"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=300",
                 "Content-Security-Policy": "default-src 'none'; sandbox", "Referrer-Policy": "no-referrer"}


class MockupRequest(BaseModel):
    model_config = {"extra": "forbid"}

    colors: list[str] | None = Field(None, max_length=40)
    force: bool = False
    reason: str = Field("", max_length=500)


async def _overview(product_id: str, **extra) -> dict:
    db = get_db()
    try:
        view = await shop_mockups.overview(db, product_id[:64])
    except LookupError as exc:
        raise HTTPException(404, "Produkt nicht gefunden.") from exc
    product = await db.shop_products.find_one({"id": product_id[:64]}, {"_id": 0})
    return {**view, "choices": shop_gallery.choices(product or {}), **extra}


def _refused(exc: Exception) -> HTTPException:
    if isinstance(exc, LookupError):
        return HTTPException(404, "Produkt oder Bild nicht gefunden.")
    return HTTPException(409 if isinstance(exc, ShopConflict) else 400, str(exc))


@router.get("/products/{product_id}/mockups")
async def mockups(product_id: str, _me: dict = Depends(require_area("finance"))):
    """Stand der Mockups je Farbe, die letzten Aufträge, die aktuellen Bilder und die Auswahl der Galerie."""
    return await _overview(product_id)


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
    return await _overview(product_id, result=result)


@router.get("/products/{product_id}/images/{image_id}/{name}")
async def image(product_id: str, image_id: str, name: str, _me: dict = Depends(require_area("finance"))):
    """Ein Bild des Produkts in einer Breite (``960.webp``) - auch nicht freigegebene."""
    path = await shop_mockups.admin_file(get_db(), product_id[:64], image_id, name)
    if path is None:
        raise HTTPException(404, "Bild nicht gefunden.")
    return FileResponse(path, media_type="image/webp", headers=IMAGE_HEADERS)


# ---------------------------------------------------------------- Galerie

class ImageChange(BaseModel):
    model_config = {"extra": "forbid"}

    alt: str | None = Field(None, max_length=400)
    color: str | None = Field(None, max_length=60)
    view: str | None = Field(None, max_length=64)
    published: bool | None = None
    reason: str = Field("", max_length=500)


class ImageOrder(BaseModel):
    model_config = {"extra": "forbid"}

    ids: list[str] = Field(..., max_length=shop_gallery.MAX_IMAGES)
    reason: str = Field("", max_length=500)


class Reasoned(BaseModel):
    model_config = {"extra": "forbid"}

    reason: str = Field("", max_length=500)


@router.post("/product-images/upload")
async def upload_photo(file: UploadFile = File(...), product_id: str = Form(..., max_length=64),
                       alt: str = Form("", max_length=400), color: str = Form("", max_length=60),
                       view: str = Form("", max_length=64), reason: str = Form("", max_length=500),
                       me: dict = Depends(require_area("finance"))):
    """Eigenes Foto (PNG/JPG) - Alt-Text Pflicht, Farbe und Ansicht frei wählbar. Am Eingang höchstens
    ``SHOP_PHOTO_MAX_MB`` (Vorgabe 20 MB, ``services/body_limits.py`` und nginx)."""
    data = await _read_upload_limited(file, shop_gallery.MAX_PHOTO_BYTES, shop_gallery.MAX_PHOTO_MB)
    try:
        row = await shop_gallery.upload_photo(get_db(), product_id, data=data, filename=file.filename or "",
                                              content_type=file.content_type or "", alt=alt, color=color, view=view,
                                              actor_id=me["id"], reason=reason)
    except (ShopError, LookupError) as exc:
        raise _refused(exc) from exc
    return await _overview(product_id, uploaded=row["id"])


@router.patch("/products/{product_id}/images/{image_id}")
async def change_image(product_id: str, image_id: str, body: ImageChange, me: dict = Depends(require_area("finance"))):
    """Alt-Text (Pflicht, nie leer), Farbe, Ansicht und Freigabe eines Bilds."""
    fields = body.model_dump(exclude_unset=True, exclude={"reason"})
    try:
        await shop_gallery.update_image(get_db(), product_id[:64], image_id, fields, actor_id=me["id"],
                                        reason=body.reason)
    except (ShopError, LookupError) as exc:
        raise _refused(exc) from exc
    return await _overview(product_id)


@router.put("/products/{product_id}/images/order")
async def order_images(product_id: str, body: ImageOrder, me: dict = Depends(require_area("finance"))):
    try:
        await shop_gallery.reorder(get_db(), product_id[:64], body.ids, actor_id=me["id"], reason=body.reason)
    except (ShopError, LookupError) as exc:
        raise _refused(exc) from exc
    return await _overview(product_id)


@router.post("/products/{product_id}/images/{image_id}/cover")
async def cover_image(product_id: str, image_id: str, body: Reasoned, me: dict = Depends(require_area("finance"))):
    try:
        await shop_gallery.set_cover(get_db(), product_id[:64], image_id, actor_id=me["id"], reason=body.reason)
    except (ShopError, LookupError) as exc:
        raise _refused(exc) from exc
    return await _overview(product_id)


@router.delete("/products/{product_id}/images/{image_id}")
async def delete_image(product_id: str, image_id: str, me: dict = Depends(require_area("finance"))):
    try:
        await shop_gallery.delete_image(get_db(), product_id[:64], image_id, actor_id=me["id"])
    except (ShopError, LookupError) as exc:
        raise _refused(exc) from exc
    return await _overview(product_id)
