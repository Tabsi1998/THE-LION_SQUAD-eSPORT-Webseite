"""Mitgliedskarte (#346): die Karte fürs eigene Konto, die Prüfseite für Partner."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from auth import get_current_user
from services import apple_wallet, google_wallet
from services.member_card import card_for, verify_token, wallet_model
from services.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/api", tags=["member-card"])


@router.get("/account/member-card")
async def my_member_card(request: Request, user: dict = Depends(get_current_user)):
    # Jeder Aufruf erzeugt einen frischen Code; wer die Karte offen hat, holt alle paar Minuten neu.
    await enforce_rate_limit(request, "member-card:issue", limit=60, window_seconds=600, subject=user["id"])
    card = await card_for(user)
    if card.get("status") == "valid":
        card["wallet"] = wallet_model(card)
        card["google_wallet"] = google_wallet.enabled()   # Knopf „Zu Google Wallet hinzufügen“ (#2692)
        card["apple_wallet"] = apple_wallet.enabled()   # Knopf „Zu Apple Wallet hinzufügen“ (#3243)
        # Erfolg „Mitgliedskarte“: die eigene, gültige Karte geöffnet - in der App oder auf der Website. Einmal reicht.
        from services.achievement_triggers import note_member_card
        await note_member_card(user["id"])
    return card


@router.post("/account/member-card/google-wallet")
async def add_to_google_wallet(request: Request, user: dict = Depends(get_current_user)):
    """Pass anlegen oder auffrischen (#2692) und den signierten Speichern-Link liefern - nur für eine gültige Karte."""
    await enforce_rate_limit(request, "member-card:google-wallet", limit=10, window_seconds=600, subject=user["id"])
    result = await google_wallet.save_link(user)
    if result["status"] == "off":
        raise HTTPException(status_code=404, detail="Google Wallet ist nicht eingerichtet.")
    if result["status"] == "none":
        raise HTTPException(status_code=409, detail="Die Karte gibt es nur für eine gültige Mitgliedschaft.")
    if result["status"] != "ok":
        raise HTTPException(status_code=502, detail="Google Wallet ist gerade nicht erreichbar. Bitte später noch einmal.")
    from services.achievement_triggers import note_member_card
    await note_member_card(user["id"])
    return {"save_url": result["save_url"]}


@router.get("/account/member-card/apple-wallet")
async def add_to_apple_wallet(request: Request, user: dict = Depends(get_current_user)):
    """Den Pass als signierte ``.pkpass``-Datei (#3243) - nur für eine gültige Karte. Ein Link statt eines Aufrufs per
    Skript: Safari öffnet die Datei direkt in Wallet. Nichts wird gespeichert; nach Austritt oder Sperre kommt keiner mehr."""
    await enforce_rate_limit(request, "member-card:apple-wallet", limit=10, window_seconds=600, subject=user["id"])
    result = await apple_wallet.pkpass_for(user)
    if result["status"] == "off":
        raise HTTPException(status_code=404, detail="Apple Wallet ist nicht eingerichtet.")
    if result["status"] != "ok":
        raise HTTPException(status_code=409, detail="Die Karte gibt es nur für eine gültige Mitgliedschaft.")
    from services.achievement_triggers import note_member_card
    await note_member_card(user["id"])
    return Response(content=result["data"], media_type=apple_wallet.MEDIA_TYPE, headers={
        "Content-Disposition": 'attachment; filename="mitgliedskarte.pkpass"',
        "Cache-Control": "no-store",
    })


@router.get("/card/verify/{token}")
async def verify_member_card(token: str, request: Request):
    """Öffentlich, damit ein Partner ohne Konto scannen kann - gedrosselt gegen Durchprobieren."""
    await enforce_rate_limit(request, "member-card:verify", limit=30, window_seconds=600)
    return await verify_token(token)
