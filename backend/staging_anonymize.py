#!/usr/bin/env python3
"""Staging-Datenbank von Personendaten befreien (#1684).

Aufruf im Staging-Backend, nachdem eine Sicherung der Produktion dort eingespielt wurde:

    docker exec -e STAGING_TEST_PASSWORD=... tls-staging-backend python staging_anonymize.py --yes

Das Werkzeug läuft nur mit ``STAGING_MODE=true`` und einem Datenbanknamen, der „staging“ enthält - nie gegen die
Produktion. Es ersetzt Namen, E-Mail-Adressen und Kennungen durch Platzhalter, löscht Sitzungen, Tokens, Push-Adressen,
Nachrichten, Versandprotokolle und Verknüpfungen und leert alle Schlüssel in den Einstellungen. Alle Konten bekommen
dasselbe Testpasswort aus ``STAGING_TEST_PASSWORD``.
"""
from __future__ import annotations

import asyncio
import os
import re
import sys

# Sammlungen mit Personenbezug, die in Staging nichts zu suchen haben (Abgleich mit services/personal_data.py).
WIPED_COLLECTIONS = (
    "refresh_tokens", "auth_sessions", "email_verification_tokens", "password_reset_tokens", "mfa_login_challenges",
    "passkeys", "passkey_challenges", "member_card_tokens", "calendar_feed_tokens", "access_links", "login_attempts",
    "user_socials", "platform_links", "platform_link_flows", "platform_link_sessions", "mobile_push_tokens",
    "web_push_subscriptions", "mobile_client_logs", "notifications", "mail_digest_items", "mail_digest_runs",
    "friendships", "user_blocks", "direct_messages", "team_chat_messages", "match_chat_messages",
    "tournament_chat_messages", "chat_attachments", "contact_messages", "email_logs", "mail_jobs",
)

# Felder eines Kontos, die auf einen Menschen zeigen. Alles andere (Rolle, Stufe, Spielstand) bleibt für Tests.
PERSONAL_FIELDS = (
    "first_name", "last_name", "nickname", "birth_date", "gender", "bio", "avatar_url", "banner_url", "website",
    "country", "state", "city", "discord_name", "discord_id", "switch_code", "steam_id", "epic_id", "psn_id",
    "xbox_id", "riot_id", "nintendo_fc", "ea_id", "battlenet_id", "phone", "address", "street", "zip", "postal_code",
    "google_sub", "google_email", "totp_secret", "mfa_secret", "recovery_codes", "dolibarr_id", "dolibarr_member_id",
)
SECRET_KEY = re.compile(r"(secret|token|api_?key|password|passwd|webhook|smtp_user|private|vapid|client_id|bot)", re.I)
MIN_PASSWORD = 12


def anonymized_user_update(user: dict, number: int, password_fields: dict) -> dict:
    """Die ``$set``/``$unset``-Änderung für ein Konto; ``number`` macht Name und Adresse eindeutig."""
    name = f"Testkonto {number}"
    handle = f"test{number}"
    update = {
        "email": f"{handle}@staging.invalid",
        "username": handle,
        "username_lower": handle,
        "display_name": name,
        **password_fields,
        "email_verified": True,
        "newsletter_consent": False,
    }
    unset = {field: "" for field in PERSONAL_FIELDS if field in user}
    unset.update({key: "" for key in user if key.endswith("_handle")})
    return {"$set": update, **({"$unset": unset} if unset else {})}


def blanked_settings(doc: dict) -> dict:
    """Alle Werte der Einstellungen, die wie ein Schlüssel heißen, auf leer - verschachtelt."""
    cleaned = {}
    for key, value in doc.items():
        if key == "_id":
            continue
        if isinstance(value, dict):
            cleaned[key] = blanked_settings(value)
        elif isinstance(value, str) and value and SECRET_KEY.search(key):
            cleaned[key] = ""
        else:
            cleaned[key] = value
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
    async for user in db.users.find({}):
        number += 1
        await db.users.update_one({"_id": user["_id"]}, anonymized_user_update(user, number, pw_fields))
    counts["users"] = number
    async for doc in db.settings.find({}):
        await db.settings.replace_one({"_id": doc["_id"]}, blanked_settings(doc))
        counts["settings"] += 1
    for name in WIPED_COLLECTIONS:
        counts["wiped"] += (await db[name].delete_many({})).deleted_count
    return counts


if __name__ == "__main__":
    if "--yes" not in sys.argv:
        raise SystemExit("Nur mit --yes: ersetzt Personendaten in der Datenbank dieses Containers.")
    print(asyncio.run(run()))
