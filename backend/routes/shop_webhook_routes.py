"""Webhook-Eingang für Printful (#1720) - bewusst öffentlich (Regel 3 in ``scripts/check-code-patterns.py``).

Printful ruft ohne Anmeldung auf; die Sicherheitsgrenze ist die Signatur (HMAC-SHA256 mit dem Geheimnis aus der
Webhook-Einrichtung, ``services/shop_printful_webhooks.py``). Höchstens 64 KB, gedrosselt je Adresse. Ohne
eingerichtetes Geheimnis bleibt die Tür zu (503). Antworten nennen nie Bestellung, Stand oder Grund im Detail.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from database import get_db
from services import shop_config
from services import shop_printful_webhooks as webhooks
from services.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/api/shop/printful", tags=["shop"])

RATE_LIMIT = 120  # Zustellungen je Adresse und Minute - Printful schickt selten mehr als eine je Auftrag und Schritt
SIGNATURE_HEADER = "x-pf-webhook-signature"


async def _read_limited(request: Request, limit: int) -> bytes | None:
    declared = request.headers.get("content-length") or ""
    if declared.isdigit() and int(declared) > limit:
        return None
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            return None
        chunks.append(chunk)
    return b"".join(chunks)


@router.post("/webhook")
async def printful_webhook(request: Request):
    await enforce_rate_limit(request, "shop:printful-webhook", limit=RATE_LIMIT, window_seconds=60)
    db = get_db()
    secret = await shop_config.printful_webhook_secret(db)
    if not secret:
        webhooks.logger.warning("[printful-webhook] rejected: no secret configured")
        raise HTTPException(503, "Webhooks sind nicht eingerichtet.")
    body = await _read_limited(request, webhooks.MAX_BODY_BYTES)
    if body is None:
        raise HTTPException(413, "Zu groß.")
    result = await webhooks.handle(db, body, request.headers.get(SIGNATURE_HEADER), secret)
    if result["result"] == "rejected":
        if result.get("reason") == "signature":
            raise HTTPException(401, "Signatur ungültig.")
        raise HTTPException(400, "Unbekanntes Format.")
    # Angewendet, doppelt oder nicht zuständig: Printful bekommt 200 und wiederholt nicht.
    return {"ok": True}
