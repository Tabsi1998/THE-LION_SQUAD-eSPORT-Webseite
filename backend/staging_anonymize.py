#!/usr/bin/env python3
"""Staging-Datenbank von Personendaten befreien (#1684).

Aufruf im Staging-Backend, nachdem eine Sicherung der Produktion dort eingespielt wurde:

    docker exec -e STAGING_TEST_PASSWORD=... tls-staging-backend python staging_anonymize.py --yes

Das Werkzeug läuft nur mit ``STAGING_MODE=true`` und einem Datenbanknamen, der „staging“ enthält - nie gegen die
Produktion. Es ersetzt Namen, E-Mail-Adressen und Kennungen durch Platzhalter, löscht Sitzungen, Tokens, Push-Adressen,
Nachrichten, Versandprotokolle und Verknüpfungen und leert alle Schlüssel in den Einstellungen. Welche Sammlungen
geleert werden, steht nicht hier, sondern kommt aus ``services/personal_data.PERSONAL``. Alle Konten bekommen
dasselbe Testpasswort aus ``STAGING_TEST_PASSWORD``.
"""
from __future__ import annotations

import asyncio
import os
import re
import sys

# Sammlungen mit Personenbezug, die in Staging nichts zu suchen haben: alle aus ``personal_data.PERSONAL`` (#1029). Die
# Liste wird abgeleitet, damit eine neue Sammlung nicht vergessen werden kann. ``users`` wird nicht gelöscht, sondern
# Konto für Konto ersetzt (Testkonten zum Anmelden).
from services.personal_data import PERSONAL  # noqa: E402

REPLACED_NOT_WIPED = frozenset({"users"})
WIPED_COLLECTIONS = tuple(name for name in PERSONAL if name not in REPLACED_NOT_WIPED)

# Außerhalb von ``settings`` liegende Geheimnisse: Sammlung -> Felder, die geleert werden (Vereinsinhalt bleibt).
BLANKED_FIELDS = {"game_servers": ("access_secret",)}

# Einstellungen, die in Staging hart aus sind (zweite Sicherung neben den leeren Schlüsseln): Dokument-``id`` -> Werte.
FORCED_SETTINGS = {
    "dolibarr": {"mode": "off", "write_enabled": False, "applications_enabled": False},
    "shop": {"enabled": False},
}

# Felder eines Kontos, die auf einen Menschen zeigen. Alles andere (Rolle, Stufe, Spielstand) bleibt für Tests.
PERSONAL_FIELDS = (
    "first_name", "last_name", "nickname", "birth_date", "gender", "bio", "avatar_url", "banner_url", "website",
    "country", "state", "city", "discord_name", "discord_id", "switch_code", "steam_id", "epic_id", "psn_id",
    "xbox_id", "riot_id", "nintendo_fc", "ea_id", "battlenet_id", "phone", "address", "street", "zip", "postal_code",
    "google_sub", "google_email", "dolibarr_id", "dolibarr_member_id",
)  # die privaten Felder (Zwei-Faktor, Passwort-Zusatz) kommen aus services/private_fields.py
SECRET_KEY = re.compile(r"(secret|token|api_?key|pass|passwd|webhook|smtp_user|private|vapid|client_id|bot|dpop|_key$)", re.I)
MIN_PASSWORD = 12


def anonymized_user_update(number: int, password_fields: dict) -> dict:
    """Die ``$set``-Änderung für ein Konto; ``number`` macht Name und Adresse eindeutig."""
    handle = f"test{number}"
    return {"$set": {
        "email": f"{handle}@staging.invalid",
        "username": handle,
        "username_lower": handle,
        "display_name": f"Testkonto {number}",
        **password_fields,
        "email_verified": True,
        "newsletter_consent": False,
    }}


def personal_fields_pipeline() -> list[dict]:
    """Update-Pipeline für alle Konten: wirft Personenfelder, private Felder und alle ``*_handle`` weg, ohne sie zu lesen."""
    from services.private_fields import PRIVATE_USER_FIELDS

    drop = sorted(set(PERSONAL_FIELDS) | set(PRIVATE_USER_FIELDS))  # das Passwort setzt anonymized_user_update danach neu
    keep = {"$and": [
        {"$not": [{"$in": ["$$this.k", drop]}]},
        {"$not": [{"$regexMatch": {"input": "$$this.k", "regex": "_handle$"}}]},
    ]}
    return [{"$replaceWith": {"$arrayToObject": {"$filter": {"input": {"$objectToArray": "$$ROOT"}, "cond": keep}}}}]


def _blank(value, secret_key: bool = False):
    if isinstance(value, dict):
        return {key: _blank(item, bool(SECRET_KEY.search(key))) for key, item in value.items()}
    if isinstance(value, list):
        return [_blank(item, secret_key) for item in value]
    if secret_key and isinstance(value, str) and value:
        return ""
    return value


def blanked_settings(doc: dict) -> dict:
    """Alle Werte der Einstellungen, die wie ein Schlüssel heißen, auf leer - verschachtelt, auch in Listen.

    Dolibarr und Shop werden zusätzlich ausgeschaltet (``FORCED_SETTINGS``), sonst blieben sie nur ohne Schlüssel
    „scharf“.
    """
    cleaned = {key: _blank(value, bool(SECRET_KEY.search(key))) for key, value in doc.items() if key != "_id"}
    cleaned.update({key: value for key, value in FORCED_SETTINGS.get(doc.get("id"), {}).items() if key in cleaned or doc.get("id") == "dolibarr"})
    return cleaned


def guard(environ=os.environ) -> str:
    """Prüft, dass dies wirklich Staging ist; liefert das Testpasswort oder wirft ``SystemExit`` mit Grund."""
    if environ.get("STAGING_MODE", "").strip().lower() != "true":
        raise SystemExit("Abbruch: STAGING_MODE ist nicht true - dieses Werkzeug läuft nur in Staging.")
    db_name = environ.get("DB_NAME", "")
    if "staging" not in db_name.lower():
        raise SystemExit(f"Abbruch: Datenbank {db_name!r} sieht nicht nach Staging aus (Name muss „staging“ enthalten).")
    password = environ.get("STAGING_TEST_PASSWORD", "")
    if len(password) < MIN_PASSWORD:
        raise SystemExit(f"Abbruch: STAGING_TEST_PASSWORD fehlt oder ist kürzer als {MIN_PASSWORD} Zeichen.")
    return password


async def run() -> dict:
    password = guard()
    from auth import password_fields
    from database import get_db

    db = get_db()
    pw_fields = password_fields(password)
    counts = {"users": 0, "settings": 0, "wiped": 0}
    number = 0
    await db.users.update_many({}, personal_fields_pipeline())
    async for user in db.users.find({}, {"_id": 1}):
        number += 1
        await db.users.update_one({"_id": user["_id"]}, anonymized_user_update(number, pw_fields))
    counts["users"] = number
    async for doc in db.settings.find({}):
        await db.settings.replace_one({"_id": doc["_id"]}, blanked_settings(doc))
        counts["settings"] += 1
    for name in WIPED_COLLECTIONS:
        counts["wiped"] += (await db[name].delete_many({})).deleted_count
    for name, fields in BLANKED_FIELDS.items():
        await db[name].update_many({}, {"$set": {field: "" for field in fields}})
    return counts


if __name__ == "__main__":
    if "--yes" not in sys.argv:
        raise SystemExit("Nur mit --yes: ersetzt Personendaten in der Datenbank dieses Containers.")
    print(asyncio.run(run()))
