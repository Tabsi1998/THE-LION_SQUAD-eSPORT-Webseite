"""Vorschau der Shop-Rechtstexte im Admin (#1702) - nur Finanzen, wie alle Shop-Routen (Regel 3 in
``scripts/check-code-patterns.py``). Solange die Texte ein Entwurf sind, gibt es keine öffentliche Route; die kommt mit
den Shop-Seiten und dem Checkout (#1712, #1714) und liefert dann dieselbe Seite aus ``services/shop_legal``."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response

from auth import require_area
from database import get_db

router = APIRouter(prefix="/api/admin/shop", tags=["shop"])


@router.get("/legal")
async def shop_legal_preview(response: Response, me: dict = Depends(require_area("finance"))):
    """Shop-Bedingungen als Rechtsseite (Abschnitte wie ``/api/settings/public/legal/{page}``), mit Fassung und
    Entwurf-Kennzeichen. Lesen ist keine Adminaktion."""
    response.headers["Cache-Control"] = "no-store"
    from services import shop_legal, site_texts
    legal, _facts = await site_texts.legal_context(get_db())
    return shop_legal.shop_terms_page(legal)
