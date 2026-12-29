"""Plattform-Konten verknüpfen (#260): Start, Rückruf, Trennen.

Der Rückruf kommt vom Browser ohne unsere Anmeldung - wer verknüpft, sagt der signierte
``state``. Er zählt nur zusammen mit dem Ablauf-Cookie des Browsers, der gestartet hat, und nur einmal
(#1027). Fehler landen als ``?link_error=`` im Profil, damit die Seite sie erklären kann.
"""
from __future__ import annotations

import logging

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel

from auth import get_current_user, require_club_admin
from database import get_db
from models import new_id, now_utc
from services import platform_links
from services.log_safe import log_safe
from services.platform_links import PLATFORMS, LinkError
from services.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/api", tags=["platform-links"])


class LinkStart(BaseModel):
    """Was die Person vor dem Start eintippt - Mastodon-Instanz, Bluesky-Handle (#547 Welle 3)."""
    input: str = ""


logger = logging.getLogger("tls.platform_links")


async def _branding(db) -> dict:
    return await db.settings.find_one({"id": "branding"}, {"_id": 0}) or {}


def _platform(platform: str) -> str:
    if platform not in PLATFORMS:
        raise HTTPException(404, "Diese Plattform gibt es nicht.")
    return platform


async def _audit(db, user_id: str, action: str, platform: str, extra: dict | None = None) -> None:
    await db.audit_logs.insert_one({"id": new_id(), "action": action, "actor_id": user_id, "target_id": user_id,
                                    "data": {"platform": platform, **(extra or {})}, "created_at": now_utc().isoformat()})


@router.get("/me/platform-links")
async def my_platform_links(me: dict = Depends(get_current_user)):
    db = get_db()
    branding = await _branding(db)
    return {
        "links": await platform_links.links_for(db, me["id"], branding),
        "available": platform_links.providers_configured(branding),
        # Abgehakt vom Verein (#558): Web und App zeigen diese Plattformen nirgends.
        "disabled": sorted(platform_links.disabled_platforms(branding)),
        "platforms": {key: {"label": spec["label"], "field": spec["field"], "delivers": spec["delivers"], "input": spec.get("input")} for key, spec in PLATFORMS.items()},
    }


# Karte „Discord verknüpfen“ in Mein Bereich (#2240): weggeklickt bleibt sie so lange weg - in Web und App gleich.
DISCORD_HINT_PAUSE = timedelta(days=30)


def _hint_paused(closed_at) -> bool:
    try:
        closed = datetime.fromisoformat(str(closed_at))
    except ValueError:
        return False
    if closed.tzinfo is None:
        closed = closed.replace(tzinfo=timezone.utc)
    return now_utc() - closed < DISCORD_HINT_PAUSE


# Nach dem Verknüpfen (#2240): einmal eine Bestätigung, was jetzt im Discord passiert - bis sie weggeklickt ist.
DISCORD_CONFIRM_FIELD = "discord_link_confirm_pending"  # in Projektionen wörtlich, sonst schlägt der Wächter für private Felder an


async def _discord_hint(db, user_id: str) -> dict:
    """Ob die Karte erscheint: Discord ist eingerichtet und nicht abgeschaltet, das Konto noch nicht verknüpft und die
    Karte nicht in den letzten 30 Tagen weggeklickt. Eben verknüpft: ``confirm`` statt der Karte, bis sie weggeklickt ist."""
    if not platform_links.providers_configured(await _branding(db)).get("discord"):
        return {"show": False}
    user = await db.users.find_one({"id": user_id}, {"_id": 0, "discord_link_hint_closed_at": 1, "discord_link_confirm_pending": 1}) or {}
    if user.get(DISCORD_CONFIRM_FIELD):
        linked = await db.platform_links.find_one({"user_id": user_id, "platform": "discord"}, {"_id": 1})
        if linked:
            return {"show": False, "confirm": True}
    if user.get("discord_link_hint_closed_at") and _hint_paused(user["discord_link_hint_closed_at"]):
        return {"show": False}
    linked = await db.platform_links.find_one({"user_id": user_id, "platform": "discord"}, {"_id": 1})
    return {"show": not linked}


@router.get("/me/discord-link-hint")
async def my_discord_link_hint(me: dict = Depends(get_current_user)):
    return await _discord_hint(get_db(), me["id"])


@router.post("/me/discord-link-hint/close")
async def close_discord_link_hint(request: Request, me: dict = Depends(get_current_user)):
    await enforce_rate_limit(request, "discord_link_hint", 20, 60, subject=me["id"])
    db = get_db()
    user = await db.users.find_one({"id": me["id"]}, {"_id": 0, "discord_link_confirm_pending": 1}) or {}
    linked = await db.platform_links.find_one({"user_id": me["id"], "platform": "discord"}, {"_id": 1})
    if user.get(DISCORD_CONFIRM_FIELD) and linked:
        # Die Bestätigung ist gelesen - die 30-Tage-Pause der Karte bleibt davon unberührt.
        await db.users.update_one({"id": me["id"]}, {"$unset": {DISCORD_CONFIRM_FIELD: ""}})
    else:
        # Die Karte ist weggeklickt. Eine liegengebliebene Bestätigung (inzwischen wieder getrennt) fällt mit weg.
        await db.users.update_one({"id": me["id"]}, {"$set": {"discord_link_hint_closed_at": now_utc().isoformat()},
                                                     "$unset": {DISCORD_CONFIRM_FIELD: ""}})
    return await _discord_hint(db, me["id"])


@router.post("/me/platform-links/{platform}/start")
async def start_platform_link(platform: str, response: Response, body: LinkStart | None = None, me: dict = Depends(get_current_user)):
    """Die Anmeldeadresse der Plattform - der Browser geht dorthin, die Plattform ruft zurück.
    Dazu ein kurzlebiges Cookie: nur dieser Browser darf den Rückruf einlösen (#1027)."""
    platform = _platform(platform)
    db = get_db()
    branding = await _branding(db)
    if not platform_links.public_base_url():
        raise HTTPException(503, "Die öffentliche Adresse der Website ist nicht gesetzt (PUBLIC_BACKEND_URL oder FRONTEND_URL).")
    try:
        state = platform_links.make_state(me["id"], platform)
        url = await platform_links.begin_link(db, platform, branding, state, (body.input if body else "") or "")
    except LinkError as exc:
        if exc.code == "input":
            raise HTTPException(400, str(exc))
        if exc.code in ("platform_error", "exchange_failed"):
            raise HTTPException(502, f"{PLATFORMS[platform]['label']}: {exc}")
        if exc.code == "disabled":
            raise HTTPException(409, f"{PLATFORMS[platform]['label']} bietet der Verein nicht an – unter Verbindungen → Alle Verbindungen abgeschaltet.")
        if exc.code == "not_configured":
            raise HTTPException(409, f"{PLATFORMS[platform]['label']} ist auf der Website noch nicht eingerichtet (Einstellungen → Twitch/Discord).")
        raise HTTPException(400, str(exc))
    cookie_name, flow_id = await platform_links.open_flow(db, me["id"], platform, state)
    response.set_cookie(cookie_name, flow_id, max_age=platform_links.STATE_MINUTES * 60, httponly=True,
                        secure=platform_links.flow_cookie_secure(), samesite="lax", path=platform_links.flow_cookie_path(platform))
    return {"url": url}


@router.get("/platform-links/bluesky/client-metadata.json")
async def bluesky_client_metadata():
    """Die Client-Metadaten der Website für Bluesky (atproto OAuth) - öffentlich, ohne Geheimnis."""
    branding = await _branding(get_db())
    return JSONResponse(platform_links.bluesky_client_metadata(branding), headers={"Cache-Control": "public, max-age=300"})


async def _greet_linked(user_id: str, discord_id: str) -> None:
    """Nach dem Verknüpfen (#626): Server zu den eigenen Spielen per Direktnachricht - im Hintergrund, nie ein Fehler."""
    from services.discord_guilds import greet_linked

    try:
        await greet_linked(get_db(), user_id, discord_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning("[platform-links] Discord-Gruß: %s", type(exc).__name__)


async def _sync_discord_servers(user_id: str) -> None:
    """Nach dem Verknüpfen (#2338): auf welchen Servern des Vereins das neue Konto ist - für „Überall dabei“."""
    from services.discord_guilds import sync_memberships

    try:
        await sync_memberships(get_db(), user_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning("[platform-links] Discord-Server abgleichen: %s", type(exc).__name__)


@router.get("/platform-links/{platform}/callback")
async def platform_link_callback(platform: str, request: Request, background: BackgroundTasks):
    """Rückruf der Plattform. Immer eine Weiterleitung ins Profil - nie eine nackte Fehlerseite."""
    if platform not in PLATFORMS:
        return RedirectResponse(platform_links.callback_target(error="unknown"), status_code=302)
    query = dict(request.query_params)
    db = get_db()
    consumed_cookie = ""
    try:
        state_payload = platform_links.read_state_payload(query.get("state"), platform)
        # Erst der Ablauf dieses Browsers (einmal, atomar) - vorher wird kein Code bei der Plattform eingelöst.
        await platform_links.consume_flow(db, request.cookies, platform, state_payload)
        consumed_cookie = platform_links.flow_cookie_name(str(state_payload.get("nonce") or ""))
        user_id = str(state_payload["sub"])
        user = await db.users.find_one({"id": user_id}, {"_id": 0, "id": 1, "is_active": 1})
        if not user or user.get("is_active") is False:
            raise LinkError("invalid", "Konto nicht gefunden")
        identity = await platform_links.fetch_identity(platform, await _branding(db), query, state_payload=state_payload, db=db)
        link = await platform_links.link_account(db, user_id, platform, identity)
    except LinkError as exc:
        # Woran es lag (Einrichtung, Plattform, Sitzung), steht nur im Server-Log. Die Adresse ins Profil trägt
        # nur den allgemeinen Code - die Seite erklärt ihn in eigenen Worten.
        logger.warning("[platform-links] %s: Rückruf fehlgeschlagen - %s (%s)", log_safe(platform), log_safe(exc.code), log_safe(exc, 300))
        return _finish(RedirectResponse(platform_links.callback_target(error=exc.code), status_code=302), platform, consumed_cookie)
    await _audit(db, user_id, "platform_link.linked", platform, {"handle": link.get("handle")})
    if platform == "discord":
        await db.users.update_one({"id": user_id}, {"$set": {DISCORD_CONFIRM_FIELD: True}})
        background.add_task(_sync_discord_servers, user_id)
        background.add_task(_greet_linked, user_id, str(link.get("external_id") or ""))
    return _finish(RedirectResponse(platform_links.callback_target(linked=platform), status_code=302), platform, consumed_cookie)


def _finish(response: RedirectResponse, platform: str, consumed_cookie: str) -> RedirectResponse:
    """Ein verbrauchter Ablauf nimmt sein Cookie mit. Passt der Rückruf nicht, bleibt das Cookie stehen -
    ein noch laufender Start in diesem Browser gilt weiter."""
    if consumed_cookie:
        response.delete_cookie(consumed_cookie, path=platform_links.flow_cookie_path(platform),
                               secure=platform_links.flow_cookie_secure(), httponly=True, samesite="lax")
    return response


@router.post("/settings/platform-links/{platform}/check")
async def check_platform_link(platform: str, me: dict = Depends(require_club_admin())):
    """Für den Admin: passen Client ID, Secret und Rückrufadresse? Discord verrät seine Redirects über den Bot-Token."""
    platform = _platform(platform)
    db = get_db()
    if not platform_links.public_base_url():
        raise HTTPException(503, "Die öffentliche Adresse der Website ist nicht gesetzt (PUBLIC_BACKEND_URL oder FRONTEND_URL).")
    branding = await _branding(db)
    bot_token = None
    if platform == "discord":
        discord = await db.settings.find_one({"id": "discord"}, {"_id": 0, "bot_token": 1}) or {}
        if discord.get("bot_token"):
            from services.secret_store import decrypt_secret
            bot_token = decrypt_secret(discord["bot_token"])
    result = await platform_links.check_provider(platform, branding, bot_token=bot_token)
    await _audit(db, me["id"], "platform_link.checked", platform, {"ok": result["ok"], "states": [c["state"] for c in result["checks"]]})
    return result


@router.delete("/me/platform-links/{platform}")
async def unlink_platform(platform: str, me: dict = Depends(get_current_user)):
    platform = _platform(platform)
    db = get_db()
    removed = await platform_links.unlink(db, me["id"], platform)
    if removed:
        await _audit(db, me["id"], "platform_link.unlinked", platform)
    return {"ok": True, "removed": removed}
