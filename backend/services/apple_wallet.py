"""Mitgliedskarte in Apple Wallet (#3243, Stufe 1): eine signierte ``.pkpass``-Datei je Abruf, ohne Update-Dienst.

Eingerichtet ist es erst, wenn der Betreiber alles in die Server-Umgebung legt (docs/BETRIEB.md „Apple Wallet“):

- ``APPLE_WALLET_PASS_TYPE_ID``: die Pass Type ID aus dem Apple-Developer-Konto (``pass.…``),
- ``APPLE_WALLET_TEAM_ID``: die Team ID des Kontos (10 Zeichen),
- ``APPLE_WALLET_CERTIFICATE``: Pass-Zertifikat und privater Schlüssel als PEM (beides in einer Datei), base64 und
  einzeilig. Der Schlüssel verlässt den Server nie.

Fehlt etwas, passt das Zertifikat nicht zur Pass Type ID oder ist es abgelaufen, gibt es keinen Knopf. Im Abnahme- und
Staging-Stand (``OUTBOUND_DISABLED``) bleibt es wie Google Wallet aus.

Der Pass ist statisch: kein ``webServiceURL``, keine Geräte-Registrierung. Gespeichert wird nur ``apple_wallet_serial`` am
Konto: eine zufällige Seriennummer, damit ein neu geladener Pass den alten ersetzt. Die Kennung des Kontos kommt nicht in
den Pass (und damit nicht in die SHA-1-Prüfsummen, die PassKit im Manifest verlangt). Jeder Abruf baut ihn frisch aus der
Karte; nach Austritt oder Sperre gibt die Website keinen mehr heraus. Ist ein Austritt eingetragen, trägt der
Pass dessen Tag als ``expirationDate`` - danach zeigt Wallet ihn als abgelaufen. „Bezahlt bis“ beendet die Karte nicht
(ein fälliger Beitrag ist kein Austritt), also auch nicht den Pass. Ein schon gespeicherter Pass ohne Austrittstag bleibt
nach Austritt oder Sperre im Wallet; ihn ungültig zu machen braucht den Update-Dienst (Stufe 2).

Im Pass stehen dieselben Daten wie im Google-Pass: Verein, Name, Nummer, Art, gültig bis und der Weg zum Prüfcode. Kein
Foto, keine E-Mail, kein Barcode (der Prüfcode gilt fünf Minuten, das kann ein statischer Pass nicht).

Aufbau nach Apples PassKit-Format: ZIP aus ``pass.json``, Bildern, ``manifest.json`` (SHA-1 je Datei) und ``signature``
(PKCS#7, abgetrennt, DER, mit dem Apple-WWDR-Zwischenzertifikat G4 aus ``assets/apple_wallet/``).
"""
from __future__ import annotations

import base64
import functools
import binascii
import hashlib
import io
import json
import logging
import os
import re
import secrets
import zipfile
from datetime import datetime, time, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.hazmat.primitives.serialization import pkcs7

from database import get_db
from services.member_card import card_details

logger = logging.getLogger(__name__)

ASSETS = Path(__file__).resolve().parent.parent / "assets" / "apple_wallet"
# Öffentliches Apple-WWDR-Zwischenzertifikat G4 (DER, von apple.com/certificateauthority, gültig bis 10.12.2030).
# Als .cer, weil .gitignore alle *.pem ausschließt.
WWDR_FILE = ASSETS / "AppleWWDRCAG4.cer"
# Aus den Wallet-Bildern von #3205 (Löwe 660×660, Banner 1032×336) in Apples Größen gerechnet.
IMAGES = ("icon.png", "icon@2x.png", "icon@3x.png", "logo.png", "logo@2x.png", "logo@3x.png", "strip.png", "strip@2x.png")
CARD_PATH = "/einstellungen/mitgliedschaft#mitgliedskarte"
MEDIA_TYPE = "application/vnd.apple.pkpass"
LOCAL_TZ = ZoneInfo("Europe/Vienna")
BACKGROUND = "rgb(10, 10, 10)"   # #0A0A0A wie die Website und der Google-Pass
FOREGROUND = "rgb(255, 255, 255)"

PASS_TYPE_ID = re.compile(r"^pass\.[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+\Z")
TEAM_ID = re.compile(r"^[A-Z0-9]{10}\Z")


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def _decode(raw: str) -> bytes | None:
    if "-----BEGIN" in raw:
        return raw.encode("utf-8")
    try:
        return base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError):
        return None


@functools.lru_cache(maxsize=1)
def _wwdr() -> x509.Certificate:
    return x509.load_der_x509_certificate(WWDR_FILE.read_bytes())


def _uid(cert: x509.Certificate) -> str:
    values = cert.subject.get_attributes_for_oid(x509.oid.NameOID.USER_ID)
    return str(values[0].value) if values else ""


def _spki(public_key) -> bytes:
    return public_key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)


@functools.lru_cache(maxsize=4)
def _load(raw: str, pass_type_id: str):
    """(Zertifikat, Schlüssel) aus dem PEM - oder ``None`` mit einem Grund. Je Umgebungswert nur einmal gelesen, denn die
    Karte fragt bei jedem Abruf, ob es den Knopf gibt."""
    data = _decode(raw)
    if data is None:
        return None, "APPLE_WALLET_CERTIFICATE ist weder PEM noch base64."
    try:
        cert = x509.load_pem_x509_certificate(data)
        key = serialization.load_pem_private_key(data, password=None)
    except (ValueError, TypeError):
        return None, "APPLE_WALLET_CERTIFICATE braucht Zertifikat und Schlüssel (ohne Kennwort) als PEM."
    if not isinstance(key, (rsa.RSAPrivateKey, ec.EllipticCurvePrivateKey)):
        return None, "Der Schlüssel in APPLE_WALLET_CERTIFICATE muss RSA oder EC sein."
    if _spki(cert.public_key()) != _spki(key.public_key()):
        return None, "Zertifikat und Schlüssel in APPLE_WALLET_CERTIFICATE gehören nicht zusammen."
    if _uid(cert) != pass_type_id:
        return None, "Das Zertifikat gehört nicht zu APPLE_WALLET_PASS_TYPE_ID."
    if cert.issuer != _wwdr().subject:
        return None, "Das Zertifikat ist nicht vom Apple-WWDR-Zwischenzertifikat G4 ausgestellt."
    return (cert, key), ""


def _signer(raw: str, pass_type_id: str, *, now: datetime | None = None):
    """Wie ``_load``, dazu die Laufzeit des Zertifikats - die prüft jeder Abruf, weil sie mit der Zeit abläuft."""
    signer, reason = _load(raw, pass_type_id)
    if signer is None:
        return None, reason
    cert = signer[0]
    moment = now or datetime.now(timezone.utc)
    if not cert.not_valid_before_utc <= moment <= cert.not_valid_after_utc:
        return None, "Das Pass-Zertifikat ist abgelaufen - im Developer-Portal erneuern."
    return signer, ""


@functools.lru_cache(maxsize=16)
def _warn_once(reason: str) -> None:
    """Ein Einrichtungsfehler steht einmal je Prozess im Protokoll, nicht bei jedem Abruf jedes Mitglieds."""
    logger.warning(f"[apple_wallet] {reason} Apple Wallet bleibt aus.")


def config():
    """(Pass Type ID, Team ID, Zertifikat, Schlüssel) - oder ``None``, wenn Apple Wallet nicht eingerichtet ist."""
    from services.outbound_guard import outbound_disabled

    pass_type_id, team_id, raw = _env("APPLE_WALLET_PASS_TYPE_ID"), _env("APPLE_WALLET_TEAM_ID"), _env("APPLE_WALLET_CERTIFICATE")
    if not pass_type_id or not team_id or not raw or outbound_disabled():
        return None
    if not PASS_TYPE_ID.fullmatch(pass_type_id) or not TEAM_ID.fullmatch(team_id):
        _warn_once("APPLE_WALLET_PASS_TYPE_ID oder APPLE_WALLET_TEAM_ID hat nicht die Form von Apple -")
        return None
    signer, reason = _signer(raw, pass_type_id)
    if signer is None:
        _warn_once(reason)
        return None
    return pass_type_id, team_id, signer[0], signer[1]


def enabled() -> bool:
    return config() is not None


async def _serial(db, user_id: str) -> str:
    """Die Seriennummer des Passes: einmal zufällig erzeugt und am Konto gemerkt, ohne Bezug zur Kennung des Kontos."""
    await db.users.update_one({"id": user_id, "apple_wallet_serial": {"$exists": False}},
                              {"$set": {"apple_wallet_serial": f"m-{secrets.token_hex(16)}"}})
    row = await db.users.find_one({"id": user_id}, {"_id": 0, "apple_wallet_serial": 1})
    return str(row["apple_wallet_serial"])   # bei zwei Abrufen zugleich gewinnt der erste, beide lesen denselben Wert


def _day(value: str | None) -> str:
    """``2027-03-31`` → ``31.03.2027``; ohne Datum „unbefristet“ wie auf der Karte."""
    if not value:
        return "unbefristet"
    match = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", str(value)[:10])
    return f"{match.group(3)}.{match.group(2)}.{match.group(1)}" if match else str(value)


def _expiration(value: str | None) -> str | None:
    """Ende des Wiener Austrittstages als ISO-Zeit - ab dann zeigt Wallet den Pass als abgelaufen."""
    match = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", str(value or "")[:10])
    if not match:
        return None
    day = datetime(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    return datetime.combine(day.date(), time(23, 59, 59), LOCAL_TZ).isoformat()


def _rgb(hex_color: str | None, fallback: str = "rgb(255, 215, 0)") -> str:
    match = re.fullmatch(r"#?([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})", str(hex_color or ""))
    if not match:
        return fallback
    return "rgb({}, {}, {})".format(*(int(part, 16) for part in match.groups()))


def pass_json(pass_type_id: str, team_id: str, serial: str, card: dict) -> dict:
    """Der Inhalt des Passes: Verein, Name, Nummer, Art, gültig bis, hinten der Weg zum Prüfcode. Kein Barcode."""
    club = str(card.get("club_name") or "Verein")
    link = f"{card['base_url']}{CARD_PATH}"
    body = {
        "formatVersion": 1,
        "passTypeIdentifier": pass_type_id,
        "teamIdentifier": team_id,
        "serialNumber": serial,
        "organizationName": club,
        "description": f"Mitgliedskarte {club}",
        "backgroundColor": BACKGROUND,
        "foregroundColor": FOREGROUND,
        "labelColor": _rgb(card.get("accent_color")),
        "sharingProhibited": True,
        "storeCard": {
            "headerFields": [{"key": "nummer", "label": "Nummer", "value": str(card.get("member_number") or "–")}],
            "secondaryFields": [
                {"key": "name", "label": "Mitglied", "value": str(card.get("name") or "Mitglied")},
                {"key": "gueltig", "label": "Gültig bis", "value": _day(card.get("valid_until"))},
            ],
            "auxiliaryFields": [{"key": "art", "label": "Art", "value": str(card.get("type_label") or "Mitglied")}],
            "backFields": [
                {"key": "pruefcode", "label": "Prüfcode", "value": link,
                 "attributedValue": f'<a href="{link}">Prüfcode öffnen</a>'},
                {"key": "hinweis", "label": "Hinweis",
                 "value": "Ein Partner prüft die Karte über den Prüfcode auf der Website. Er gilt fünf Minuten."},
            ],
        },
    }
    expires = _expiration(card.get("membership_ends"))   # nur ein Austritt, nie „bezahlt bis“
    if expires:
        body["expirationDate"] = expires
    return body


def _sign(manifest: bytes, cert, key) -> bytes:
    return (
        pkcs7.PKCS7SignatureBuilder()
        .set_data(manifest)
        .add_signer(cert, key, hashes.SHA256())
        .add_certificate(_wwdr())
        .sign(serialization.Encoding.DER, [pkcs7.PKCS7Options.DetachedSignature, pkcs7.PKCS7Options.Binary])
    )


def build_pkpass(body: dict, cert, key) -> bytes:
    files = {"pass.json": json.dumps(body, ensure_ascii=False, indent=2).encode("utf-8")}
    for name in IMAGES:
        files[name] = (ASSETS / name).read_bytes()
    manifest = json.dumps({name: hashlib.sha1(data).hexdigest() for name, data in files.items()},  # nosec B324 - PassKit verlangt SHA-1
                          sort_keys=True).encode("utf-8")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
        archive.writestr("manifest.json", manifest)
        archive.writestr("signature", _sign(manifest, cert, key))
    return out.getvalue()


async def pkpass_for(user: dict, db=None) -> dict:
    """Den Pass bauen. ``status``: ``ok`` (mit ``data``), ``off`` (nicht eingerichtet) oder ``none`` (keine gültige Karte)."""
    db = db if db is not None else get_db()
    setup = config()
    if setup is None:
        return {"status": "off"}
    pass_type_id, team_id, cert, key = setup
    # Gesperrt oder deaktiviert: kein Pass, auch wenn die Mitgliedschaft noch läuft - wie der Google-Abgleich.
    if not await db.users.count_documents({"id": user["id"], "is_active": {"$ne": False}, "is_banned": {"$ne": True}}):
        return {"status": "none"}
    card = await card_details(user, db)
    if card.get("status") != "valid":
        return {"status": "none"}
    serial = await _serial(db, user["id"])
    return {"status": "ok", "data": build_pkpass(pass_json(pass_type_id, team_id, serial, card), cert, key)}
