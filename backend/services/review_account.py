"""Prüfkonto für die App-Stores (#3146): Apple und Google brauchen für die Store-Prüfung ein Testkonto.

Ein Knopf in der Verwaltung legt es an - ohne echtes Postfach:

- Die Anmeldekennung ist eine erzeugte Adresse unter ``example.com`` (IANA-reserviert, kommt nie an). An sie geht
  keine Mail hinaus (``services.outbound_guard.undeliverable_address``), die Bestätigung übernimmt der Admin.
- Rolle Spieler, Mitgliedschaft aktiv (ohne Mitgliedsnummer, Quelle ``review_account``), Profil privat, keine
  Personendaten - es sieht nur, was jedes Mitglied sieht.
- Das Passwort wird nur beim Anlegen einmal zurückgegeben und nirgends gespeichert außer als Hash; nie geloggt.
- Sperren und Löschen per Knopf; nach ``LIFETIME_DAYS`` Tagen sperrt der Scheduler es von selbst.
- Jeder Schritt steht im Audit-Protokoll.

Es gibt höchstens ein nicht gelöschtes Prüfkonto. Gefunden wird es über ``review_account: True`` am Konto.
"""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta

from auth import password_fields
from models import new_id, now_utc
from services.notification_preferences import new_account_preferences
from services.onboarding import new_account_fields as onboarding_fields
from services.outbound_guard import REVIEW_LOGIN_DOMAIN, REVIEW_LOGIN_PREFIX
from services.usernames import username_fields, username_taken

LIFETIME_DAYS = 60
DISPLAY_NAME = "App Review"
USERNAME_BASE = "AppReview"
MEMBERSHIP_SOURCE = "review_account"
# Ohne Verwechsler (0/O, 1/l/I), damit Prüfer es fehlerfrei abtippen können.
_ALPHABET = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
SYSTEM_ACTOR = "system:review_account"


class ReviewAccountExists(Exception):
    """Es gibt schon ein Prüfkonto - erst löschen, dann neu anlegen."""


def new_password() -> str:
    """Vier Gruppen zu fünf Zeichen (rund 116 Bit), mit Bindestrich lesbar."""
    return "-".join("".join(secrets.choice(_ALPHABET) for _ in range(5)) for _ in range(4))


def new_login() -> str:
    return f"{REVIEW_LOGIN_PREFIX}{secrets.token_hex(4)}@{REVIEW_LOGIN_DOMAIN}"


async def _free_username(db) -> str:
    if not await username_taken(db, USERNAME_BASE):
        return USERNAME_BASE
    while True:
        candidate = f"{USERNAME_BASE}{secrets.randbelow(9000) + 1000}"
        if not await username_taken(db, candidate):
            return candidate


# Nur was Status, Sperren und Löschen brauchen - keine privaten Felder (Passwort-Hash, Adresse).
_STATUS_FIELDS = {"_id": 0, "id": 1, "username": 1, "created_at": 1, "is_active": 1, "review_account_expires_at": 1,
                  "review_account_locked_reason": 1, "review_account_locked_at": 1}


async def current(db) -> dict | None:
    return await db.users.find_one({"review_account": True}, _STATUS_FIELDS)


def _parse(value) -> datetime | None:
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def status_of(user: dict | None) -> dict:
    """Was die Verwaltung sieht - ohne Passwort. Die Kennung bleibt verborgen; sie stand einmal beim Anlegen da."""
    if not user:
        return {"exists": False, "lifetime_days": LIFETIME_DAYS}
    return {
        "exists": True,
        "lifetime_days": LIFETIME_DAYS,
        "user_id": user.get("id"),
        "username": user.get("username"),
        "created_at": user.get("created_at"),
        "expires_at": user.get("review_account_expires_at"),
        "locked": user.get("is_active") is False,
        "locked_reason": user.get("review_account_locked_reason"),
        "locked_at": user.get("review_account_locked_at"),
    }


async def _audit(db, action: str, actor_id: str, target_id: str, data: dict | None = None) -> None:
    await db.audit_logs.insert_one({"id": new_id(), "action": action, "target_id": target_id, "actor_id": actor_id,
                                    "data": data or {}, "created_at": now_utc().isoformat()})


async def create(db, actor_id: str) -> dict:
    """Legt das Prüfkonto an und gibt Kennung und Passwort genau einmal zurück."""
    if await current(db):
        raise ReviewAccountExists()
    now = now_utc()
    login = new_login()
    password = new_password()
    username = await _free_username(db)
    user_id = new_id()
    user_doc = {
        "id": user_id,
        "email": login,
        **username_fields(username),
        "username_chosen": True,
        **password_fields(password),
        "display_name": DISPLAY_NAME,
        "avatar_url": None, "banner_url": None,
        "role": "player",
        "roles": ["player"],
        "user_type": "club_member",
        "is_club_member": True,
        "first_name": None, "last_name": None, "nickname": None, "birth_date": None, "gender": None, "bio": None,
        "favorite_games": [],
        "privacy_public_profile": False,
        "profile_visibility": {},
        "dm_privacy": "everyone",
        "is_active": True, "is_banned": False,
        # Kein Postfach: der Admin bestätigt beim Anlegen. Das Kennzeichen hält das Konto aus der Dolibarr-Zuordnung.
        "email_verified": True, "email_verified_manually": True, "email_verified_at": now,
        "accepted_privacy": True, "accepted_terms": True, "newsletter_consent": False,
        "notification_preferences": new_account_preferences(False),
        "password_login_available": True,
        **onboarding_fields(),
        "review_account": True,
        "review_account_expires_at": (now + timedelta(days=LIFETIME_DAYS)).isoformat(),
        "created_by": actor_id,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
    }
    await db.users.insert_one(user_doc)
    user_doc.pop("_id", None)
    await db.memberships.insert_one({
        "id": new_id(),
        "user_id": user_id,
        "member_status": "active",
        "membership_type": "guest",
        "member_since": now.isoformat(),
        "member_since_precision": "day",
        "internal_role": None,
        "notes": "Prüfkonto für die App-Stores",
        "show_member_number_publicly": False,
        "source": MEMBERSHIP_SOURCE,
        "history": [{"actor_id": actor_id, "at": now.isoformat(), "from_status": None, "to_status": "active",
                     "notes": "Prüfkonto für die App-Stores"}],
        "created_at": now.isoformat(),
        "created_by": actor_id,
    })
    await _audit(db, "review_account.create", actor_id, user_id, {"username": username})
    return {"login": login, "password": password, "status": status_of(user_doc)}


async def lock(db, actor_id: str, reason: str = "manual") -> dict | None:
    """Sperrt das Prüfkonto und beendet seine Sitzungen. ``None``, wenn es keines gibt."""
    user = await current(db)
    if not user:
        return None
    if user.get("is_active") is False:
        return status_of(user)
    now = now_utc()
    await db.users.update_one({"id": user["id"]}, {"$set": {
        "is_active": False, "review_account_locked_reason": reason, "review_account_locked_at": now.isoformat(),
        "updated_at": now.isoformat(),
    }})
    await db.auth_sessions.update_many({"user_id": user["id"], "revoked": {"$ne": True}},
                                       {"$set": {"revoked": True, "revoked_at": now, "revocation_reason": "review_account_locked"}})
    await _audit(db, "review_account.lock", actor_id, user["id"], {"reason": reason})
    return status_of(await current(db))


async def delete(db, actor_id: str) -> bool:
    """Löscht das Prüfkonto über die normale Anonymisierung - Spuren aus der Prüfung (Chats, Anmeldungen) gehen mit."""
    user = await current(db)
    if not user:
        return False
    from routes.dsgvo_routes import _anonymize_user_data

    await _anonymize_user_data(db, user["id"], actor_id, "user.admin_anonymize")
    await db.users.update_one({"id": user["id"]}, {"$set": {"review_account_deleted": True}, "$unset": {"review_account": ""}})
    await _audit(db, "review_account.delete", actor_id, user["id"])
    return True


async def lock_expired(db) -> int:
    """Scheduler: ein abgelaufenes Prüfkonto sperrt sich von selbst."""
    user = await current(db)
    if not user or user.get("is_active") is False:
        return 0
    expires = _parse(user.get("review_account_expires_at"))
    if not expires or expires > now_utc():
        return 0
    await lock(db, SYSTEM_ACTOR, reason="expired")
    return 1
