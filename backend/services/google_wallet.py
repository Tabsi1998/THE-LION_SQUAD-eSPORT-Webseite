"""Mitgliedskarte in Google Wallet (#2692): ein „Generic Pass“ je Mitglied, kostenlos über die Google Wallet API.

Eingerichtet ist es erst, wenn der Betreiber beides in die Server-Umgebung legt (docs/BETRIEB.md „Google Wallet“):

- ``GOOGLE_WALLET_ISSUER_ID``: die Aussteller-ID aus der Google Pay & Wallet Console (nur Ziffern),
- ``GOOGLE_WALLET_CREDENTIALS``: der JSON-Schlüssel eines Dienstkontos mit Zugriff auf die Wallet API - als JSON
  oder base64, einzeilig. Er verlässt den Server nie.

Fehlt eins davon, gibt es keinen Knopf und keinen Abgleich. Im Abnahme- und Staging-Stand (``OUTBOUND_DISABLED``)
bleibt es ebenfalls aus.

Ablauf: „Zu Google Wallet hinzufügen“ legt die Klasse (einmal) und das Objekt des Mitglieds über die REST-API an oder
schreibt es neu, und gibt einen signierten Speichern-Link (``https://pay.google.com/gp/v/save/<JWT>``) zurück, der nur
auf das Objekt verweist. Der nächtliche Abgleich schreibt geänderte Karten neu und setzt den Pass auf „inaktiv“,
sobald die Karte nicht mehr gilt (Austritt, Konto gelöscht oder gesperrt); danach ist der Eintrag weg.

Bewusst nicht im Pass (offen in #2692, vom Obmann am 07.12.2026 vertagt): kein Foto und kein QR-Prüfcode. Der Pass
führt mit „Prüfcode öffnen“ zur Karte auf der Website, dort gibt es den Code, der fünf Minuten gilt.
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import json
import logging
import os
import re
import time
from typing import Any, Awaitable, Callable
from urllib.parse import quote

import httpx

from database import get_db
from models import now_utc
from services.club_name import CLUB_NAME
from services.member_card import card_details

logger = logging.getLogger(__name__)

API = "https://walletobjects.googleapis.com/walletobjects/v1"
SCOPE = "https://www.googleapis.com/auth/wallet_object.issuer"
SAVE_URL = "https://pay.google.com/gp/v/save/"
CLASS_SUFFIX = "mitgliedskarte"
CARD_PATH = "/einstellungen/mitgliedschaft#mitgliedskarte"
BACKGROUND = "#0A0A0A"   # Grundfarbe der Website (design_guidelines.json), auch Grund von Logo und Hero
LOGO_PATH = "/assets/brand/wallet/google-wallet-logo.png"   # 660×660, Google schneidet es rund aus
HERO_PATH = "/assets/brand/wallet/google-wallet-hero.png"   # 1032×336, Vereinsbanner unten im Pass
TIMEOUT = 15.0

# Verankert und mit festen Obergrenzen - keine Rückverfolgung über lange Eingaben.
OBJECT_ID = re.compile(r"^[0-9]{1,32}\.[A-Za-z0-9_.-]{1,96}\Z")

TokenSource = Callable[[dict], Awaitable[str]]


class WalletError(Exception):
    """Google Wallet nicht erreichbar oder Anfrage abgelehnt - der Text taugt für Protokoll und Antwort."""


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def _credentials(raw: str) -> dict | None:
    text = raw
    if not raw.lstrip().startswith("{"):
        try:
            text = base64.b64decode(raw, validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError):
            return None
    try:
        info = json.loads(text)
    except ValueError:
        return None
    if not isinstance(info, dict) or info.get("type") != "service_account":
        return None
    if not info.get("client_email") or not info.get("private_key"):
        return None
    return info


def config() -> tuple[str, dict] | None:
    """(Aussteller-ID, Dienstkonto) - oder ``None``, wenn Google Wallet nicht eingerichtet ist."""
    from services.outbound_guard import outbound_disabled

    issuer, raw = _env("GOOGLE_WALLET_ISSUER_ID"), _env("GOOGLE_WALLET_CREDENTIALS")
    if not issuer or not raw or not issuer.isdigit() or outbound_disabled():
        return None
    info = _credentials(raw)
    if info is None:
        logger.warning("[google_wallet] GOOGLE_WALLET_CREDENTIALS ist kein Schlüssel eines Dienstkontos - Google Wallet bleibt aus.")
        return None
    return issuer, info


def enabled() -> bool:
    return config() is not None


def class_id(issuer: str) -> str:
    return f"{issuer}.{CLASS_SUFFIX}"


def object_id(issuer: str, user_id: str) -> str:
    # Erlaubt sind Buchstaben, Ziffern, „.“, „_“ und „-“; die Konto-ID ist eine UUID.
    return f"{issuer}.m-{re.sub(r'[^A-Za-z0-9_-]', '', str(user_id))}"


def object_path(oid: str) -> str:
    """Adresse eines Objekts bei Google. Die ID muss „<Aussteller>.<Name>“ sein - nur Ziffern, dann Buchstaben, Ziffern,
    „.“, „_“ und „-“ -, sonst ``ValueError``; so kann ein gespeicherter Wert nie einen anderen Pfad treffen."""
    if not isinstance(oid, str) or len(oid) > 129 or not OBJECT_ID.fullmatch(oid):
        raise ValueError("Ungültige Objekt-ID für Google Wallet.")
    return f"{API}/genericObject/{quote(oid, safe='')}"


def _local(value: str) -> dict:
    return {"defaultValue": {"language": "de", "value": value}}


def _day(value: str | None) -> str:
    """``2027-03-31`` → ``31.03.2027``; ohne Datum „unbefristet“ wie auf der Karte."""
    if not value:
        return "unbefristet"
    match = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", str(value)[:10])
    return f"{match.group(3)}.{match.group(2)}.{match.group(1)}" if match else str(value)


def _image(uri: str, description: str) -> dict:
    return {"sourceUri": {"uri": uri}, "contentDescription": _local(description)}


def pass_object(issuer: str, user_id: str, card: dict) -> dict:
    """Das Objekt des Mitglieds: Verein, Name, Nummer, Art, gültig bis und der Weg zum Prüfcode. Kein Foto, kein Barcode.
    Logo und Hero sind feste Vereinsbilder von der eigenen Website, keine Daten des Mitglieds."""
    modules = [
        {"id": "nummer", "header": "Nummer", "body": str(card.get("member_number") or "–")},
        {"id": "art", "header": "Art", "body": str(card.get("type_label") or "Mitglied")},
        {"id": "gueltig", "header": "Gültig bis", "body": _day(card.get("valid_until"))},
    ]
    return {
        "id": object_id(issuer, user_id),
        "classId": class_id(issuer),
        "state": "ACTIVE",
        "cardTitle": _local(str(card.get("club_name") or "Verein")),
        "subheader": _local("Mitglied"),
        "header": _local(str(card.get("name") or "Mitglied")),
        "hexBackgroundColor": BACKGROUND,
        "logo": _image(f"{card['base_url']}{LOGO_PATH}", f"Löwe von {CLUB_NAME}"),
        "heroImage": _image(f"{card['base_url']}{HERO_PATH}", f"Banner von {CLUB_NAME}"),
        "textModulesData": modules,
        "linksModuleData": {"uris": [{"id": "pruefcode", "uri": f"{card['base_url']}{CARD_PATH}",
                                      "description": "Prüfcode öffnen"}]},
    }


def digest(body: dict) -> str:
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def save_jwt(info: dict, issuer: str, user_id: str, origin: str, *, now: int | None = None) -> str:
    """Der signierte Speichern-Link verweist nur auf das schon angelegte Objekt - keine Daten im Link."""
    import jwt

    issued = int(now if now is not None else time.time())
    claims = {
        "iss": info["client_email"],
        "aud": "google",
        "typ": "savetowallet",
        "iat": issued,
        "origins": [origin],
        "payload": {"genericObjects": [{"id": object_id(issuer, user_id), "classId": class_id(issuer)}]},
    }
    headers = {"kid": info["private_key_id"]} if info.get("private_key_id") else None
    return jwt.encode(claims, info["private_key"], algorithm="RS256", headers=headers)


def _access_token_blocking(info: dict) -> str:
    from google.auth.transport.requests import Request
    from google.oauth2 import service_account

    credentials = service_account.Credentials.from_service_account_info(info, scopes=[SCOPE])
    credentials.refresh(Request())
    return str(credentials.token)


async def access_token(info: dict) -> str:
    try:
        return await asyncio.to_thread(_access_token_blocking, info)
    except Exception as exc:  # google-auth wirft eigene Fehler; der Text bleibt draußen.
        raise WalletError("Anmeldung des Dienstkontos bei Google fehlgeschlagen.") from exc


def _reason(exc: Exception) -> str:
    if isinstance(exc, httpx.TimeoutException):
        return "Google Wallet antwortet nicht (Zeitüberschreitung)."
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        if code in (401, 403):
            return f"Kein Zugriff auf Google Wallet (HTTP {code}) - Dienstkonto in der Wallet Console eintragen."
        return f"Google Wallet antwortet mit HTTP {code}."
    return "Google Wallet nicht erreichbar."


class _Api:
    """Die drei Aufrufe, die es braucht: Klasse anlegen, Objekt anlegen oder ersetzen, Objekt auf inaktiv setzen."""

    def __init__(self, client: httpx.AsyncClient, token: str):
        self.client = client
        self.headers = {"Authorization": f"Bearer {token}"}

    async def ensure_class(self, issuer: str) -> None:
        response = await self.client.post(f"{API}/genericClass", headers=self.headers, json={"id": class_id(issuer)})
        if response.status_code != 409:   # 409: gibt es schon
            response.raise_for_status()

    async def put_object(self, body: dict) -> None:
        path = object_path(body["id"])   # erst prüfen, dann schicken
        response = await self.client.post(f"{API}/genericObject", headers=self.headers, json=body)
        if response.status_code == 409:
            response = await self.client.put(path, headers=self.headers, json=body)
        response.raise_for_status()

    async def deactivate(self, oid: str) -> None:
        response = await self.client.patch(object_path(oid), headers=self.headers, json={"state": "INACTIVE"})
        if response.status_code != 404:   # 404: nie gespeichert oder schon weg - nichts mehr zu tun
            response.raise_for_status()


async def save_link(user: dict, db=None, *, client: httpx.AsyncClient | None = None,
                    token_source: TokenSource = access_token) -> dict:
    """Pass anlegen oder auffrischen und den Speichern-Link liefern. ``status``: ``ok``, ``off`` (nicht eingerichtet),
    ``none`` (keine gültige Karte) oder ``error``."""
    db = db if db is not None else get_db()
    setup = config()
    if setup is None:
        return {"status": "off"}
    issuer, info = setup
    card = await card_details(user, db)
    if card.get("status") != "valid":
        return {"status": "none"}
    body = pass_object(issuer, user["id"], card)
    own = client is None
    http = client or httpx.AsyncClient(timeout=TIMEOUT)
    try:
        api = _Api(http, await token_source(info))
        await api.ensure_class(issuer)
        await api.put_object(body)
    except (WalletError, ValueError) as exc:
        logger.warning(f"[google_wallet] save: {exc}")
        return {"status": "error"}
    except httpx.HTTPError as exc:
        logger.warning(f"[google_wallet] save: {_reason(exc)}")
        return {"status": "error"}
    finally:
        if own:
            await http.aclose()
    await db.google_wallet_passes.update_one(
        {"user_id": user["id"]},
        {"$set": {"user_id": user["id"], "object_id": body["id"], "digest": digest(body), "updated_at": now_utc()},
         "$setOnInsert": {"created_at": now_utc()}},
        upsert=True,
    )
    return {"status": "ok", "save_url": SAVE_URL + save_jwt(info, issuer, user["id"], card["base_url"])}


async def sync(db=None, *, client: httpx.AsyncClient | None = None, token_source: TokenSource = access_token) -> dict:
    """Nächtlicher Abgleich: geänderte Karten neu schreiben, nicht mehr gültige auf inaktiv setzen und vergessen."""
    db = db if db is not None else get_db()
    setup = config()
    if setup is None:
        return {"skipped": "off"}
    issuer, info = setup
    rows = await db.google_wallet_passes.find({}, {"_id": 0}).to_list(None)
    result: dict[str, Any] = {"updated": 0, "deactivated": 0, "unchanged": 0, "failed": 0}
    if not rows:
        return result
    own = client is None
    http = client or httpx.AsyncClient(timeout=TIMEOUT)
    try:
        try:
            api = _Api(http, await token_source(info))
        except WalletError as exc:
            logger.warning(f"[google_wallet] sync: {exc}")
            return {**result, "failed": len(rows)}
        for row in rows:
            user_id = row["user_id"]
            user = await db.users.find_one({"id": user_id, "is_active": True, "is_banned": {"$ne": True}},
                                           {"_id": 0, "id": 1, "username": 1, "display_name": 1})
            card = await card_details(user, db) if user else {"status": "none"}
            try:
                if card.get("status") == "valid":
                    body = pass_object(issuer, user_id, card)
                    if digest(body) == row.get("digest"):
                        result["unchanged"] += 1
                        continue
                    await api.put_object(body)
                    await db.google_wallet_passes.update_one({"user_id": user_id},
                                                             {"$set": {"digest": digest(body), "updated_at": now_utc()}})
                    result["updated"] += 1
                else:
                    await api.deactivate(row.get("object_id") or object_id(issuer, user_id))
                    await db.google_wallet_passes.delete_one({"user_id": user_id})
                    result["deactivated"] += 1
            except httpx.HTTPError as exc:
                logger.warning(f"[google_wallet] sync: {_reason(exc)}")
                result["failed"] += 1
            except ValueError as exc:   # kaputte gespeicherte ID: nichts schicken, Eintrag zur Prüfung behalten
                logger.warning(f"[google_wallet] sync: {exc}")
                result["failed"] += 1
    finally:
        if own:
            await http.aclose()
    return result
