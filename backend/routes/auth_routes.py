"""Authentication routes."""
from services.club_name import CLUB_NAME
import logging
import os
import secrets
from urllib.parse import quote
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Response, Request, HTTPException, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
from starlette.concurrency import run_in_threadpool
from database import get_db
from auth import (
    password_fields, verify_user_password_async, verify_and_upgrade_password, run_password_work, create_access_token,
    create_refresh_token,
    set_auth_cookies, clear_auth_cookies, get_current_user, get_optional_user, _decode,
    hash_token, refresh_expires_at, as_utc_datetime, token_remembers,
)
from email_service import send_template, _site_base_url
from models import (
    UserRegister, UserLogin, ForgotPasswordBody, ResetPasswordBody, ChangePasswordBody,
    now_utc, new_id,
)
from services.rate_limit import enforce_rate_limit, get_client_ip, keyed_subject, release_rate_limit
from services.auth_settings import effective_ip_limits, load_auth_settings
from services.google_identity import GoogleIdentityError, verify_google_credential
from services.secret_store import decrypt_secret, encrypt_secret
from services.totp import generate_recovery_codes, generate_totp_secret, matching_totp_counter, provisioning_uri
from services.return_path import safe_next_path
from services.log_safe import log_safe
from services.xp_view import frame_level as own_frame_level
from services.notification_preferences import new_account_preferences
from services.onboarding import new_account_fields as onboarding_fields
from services import maintenance
from services.private_fields import strip_private
from services.usernames import (USERNAME_RESERVED, auto_named_ids, neutral_username, username_fields, username_reserved,
                                username_state, username_taken)

router = APIRouter(prefix="/api/auth", tags=["auth"])
logger = logging.getLogger("tls.auth")

BRUTE_FORCE_MAX = 7
LOGIN_PER_IP_PER_MINUTE = 30  # Vorgabe; eingestellt wird unter Verwaltung -> System -> Zugang (#1802)
# Für alle hinter einem gemeinsamen Anschluss (Hallen-WLAN): nicht „falsches Passwort“, sondern kurz warten.
LOGIN_IP_LIMIT_MESSAGE = "Zu viele Anmeldungen aus diesem Netz. Bitte versuche es in {wait} erneut."
REGISTER_IP_LIMIT_MESSAGE = "Zu viele Registrierungen aus diesem Netz. Bitte versuche es in {wait} erneut."
BRUTE_FORCE_WINDOW_MIN = 15
REFRESH_REPLAY_GRACE_SECONDS = 10
# Dasselbe Gerät der App (Kennung in `X-Device-Id`, #942) darf eine gerade gedrehte Erneuerung länger wiederholen:
# beim App-Start können Wiederherstellung und ein 401-Nachschlag denselben Token erneuern, auch bei langsamem Netz.
DEVICE_REPLAY_GRACE_SECONDS = 60
DEVICE_HEADER_MAX = 120
ADMIN_ROLES = {"tournament_admin", "club_admin", "superadmin"}


class MobileRefreshBody(BaseModel):
    refresh_token: str


class MobileLogoutBody(BaseModel):
    refresh_token: str | None = None


class GoogleCredentialBody(BaseModel):
    credential: str = ""
    intent: str = "login"
    remember: bool = True
    accept_privacy: bool = False
    accept_terms: bool = False
    newsletter_consent: bool = False


class EmailVerificationBody(BaseModel):
    token: str = ""


class MfaPasswordBody(BaseModel):
    current_password: str = ""


class MfaCodeBody(BaseModel):
    code: str = ""


class MfaDisableBody(BaseModel):
    current_password: str = ""
    code: str = ""


class MfaLoginBody(BaseModel):
    ticket: str = ""
    code: str = ""
    client: str = "web"


class MfaCancelBody(BaseModel):
    ticket: str = Field(default="", max_length=512)


class ConsentBody(BaseModel):
    accept_privacy: bool = False
    accept_terms: bool = False


async def _enforce_login_ip_limit(request: Request, settings: dict) -> None:
    """Grenze je Adresse für Web und App (#1510, #1802) - Wert aus der Verwaltung, im Event-Zeitraum der Event-Wert."""
    limit = effective_ip_limits(settings)["login_per_minute"]
    await enforce_rate_limit(request, "auth:login:ip", limit=limit, window_seconds=60, message=LOGIN_IP_LIMIT_MESSAGE)


async def _enforce_register_ip_limit(request: Request, settings: dict) -> None:
    limit = effective_ip_limits(settings)["register_per_hour"]
    await enforce_rate_limit(
        request, "auth:register:ip", limit=limit, window_seconds=3600, message=REGISTER_IP_LIMIT_MESSAGE,
    )


async def _check_brute_force(db, identifier: str):
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=BRUTE_FORCE_WINDOW_MIN)
    count = await db.login_attempts.count_documents({
        "identifier": identifier,
        "created_at": {"$gte": cutoff},
    })
    if count >= BRUTE_FORCE_MAX:
        raise HTTPException(
            status_code=429,
            detail="Zu viele Loginversuche. Bitte in 15 Minuten erneut versuchen."
        )


def _client_identifier(request: Request, email: str) -> str:
    return f"{get_client_ip(request)}:{email}"


async def _record_failed(db, identifier: str):
    await db.login_attempts.insert_one({
        "id": new_id(),
        "identifier": identifier,
        "created_at": datetime.now(timezone.utc),
    })


async def _clear_failed(db, identifier: str):
    await db.login_attempts.delete_many({"identifier": identifier})


async def _record_registration_consents(
    db,
    user_id: str,
    *,
    privacy: bool,
    terms: bool,
    newsletter: bool,
    source: str,
) -> None:
    timestamp = now_utc()
    rows = []
    if privacy:
        rows.append({"type": "privacy", "version": os.environ.get("PRIVACY_POLICY_VERSION", "2026-08-26")})
    if terms:
        rows.append({"type": "terms", "version": os.environ.get("TERMS_VERSION", "2026-08-26")})
    rows.append({"type": "newsletter", "version": "1", "granted": bool(newsletter)})
    documents = [{
        "id": new_id(),
        "user_id": user_id,
        "consent_type": row["type"],
        "policy_version": row["version"],
        "granted": row.get("granted", True),
        "source": source,
        "created_at": timestamp,
    } for row in rows]
    if documents:
        await db.consent_records.insert_many(documents)


async def _send_email_verification(db, user: dict) -> None:
    token = secrets.token_urlsafe(32)
    now = now_utc()
    # Keep earlier, unexpired links usable until one is redeemed. A public
    # resend request (or a delayed/failed mail) must not invalidate the link
    # already in the account owner's inbox. verify_email consumes all links.
    await db.email_verification_tokens.insert_one({
        "id": new_id(),
        "token_hash": hash_token(token),
        "user_id": user["id"],
        "used": False,
        "created_at": now,
        "expires_at": now + timedelta(hours=24),
    })
    frontend = await _site_base_url()
    verification_url = f"{frontend}/verify-email?token={token}"
    # Wohin es nach der Bestätigung geht (#1225): das beim Registrieren geprüfte Ziel, als Pfad dieser Website.
    next_path = safe_next_path(user.get("signup_next"))
    if next_path:
        verification_url += f"&next={quote(next_path, safe='')}"
    await send_template(
        "email_verification",
        user["email"],
        display_name=user.get("display_name") or user.get("username"),
        verification_url=verification_url,
        dedupe_key=f"email-verification:{user['id']}:{hash_token(token)[:12]}",
    )


def _request_identity(request: Request) -> tuple[str, str]:
    return (str(request.headers.get("user-agent") or "")[:512], get_client_ip(request))


def _device_identity(request: Request) -> dict:
    """Das Gerät der App (#942): Kennung je Installation und ein Name wie „Pixel 9 · Android 16“ aus den Kopfzeilen
    `X-Device-Id` und `X-Device-Name` - die Website schickt nichts, dann bleibt beides leer."""
    device_id = str(request.headers.get("x-device-id") or "").strip()[:80]
    device_name = " ".join(str(request.headers.get("x-device-name") or "").split())[:DEVICE_HEADER_MAX]
    return {"device_id": device_id or None, "device_name": device_name or None}


# Konto deaktiviert oder gesperrt (#2477): App und Website erkennen das an diesem Kennzeichen, nicht am Text.
ACCOUNT_INACTIVE = {"X-Auth-Error": "account_inactive"}
ACCOUNT_BANNED = {"X-Auth-Error": "account_banned"}


def _eligible_session_user(user: dict | None) -> dict:
    if not user:
        raise HTTPException(status_code=401, detail="Dieses Konto gibt es nicht mehr.")
    if user.get("is_active") is False:
        raise HTTPException(status_code=403, detail="Konto deaktiviert", headers=ACCOUNT_INACTIVE)
    if user.get("is_banned"):
        raise HTTPException(status_code=403, detail="Konto gesperrt", headers=ACCOUNT_BANNED)
    if user.get("password_setup_required"):
        raise HTTPException(status_code=403, detail="Bitte zuerst ein Passwort erstellen")
    return user


MFA_ATTEMPTS_PER_LOGIN = 5
MFA_ATTEMPTS_PER_ACCOUNT = 10  # Fehlversuche je Viertelstunde, über alle offenen Anmeldungen eines Kontos
RESET_CLAIM_MINUTES = 2  # so lange hält eine Anfrage einen Link fest, während sie das Passwort setzt
# Die MFA-Abfrage gilt nicht mehr (#996): abgelaufen, verbraucht, abgebrochen, abgelöst oder ein anderes Gerät. Dann hilft
# kein weiterer Code, nur eine neue Anmeldung - App und Website erkennen das an diesem Kennzeichen, nicht am Text.
MFA_CHALLENGE_INVALID = {"X-Auth-Error": "mfa_challenge_invalid"}


def _requires_admin_mfa(user: dict) -> bool:
    """Wer Zwei-Faktor eingerichtet hat, wird beim Anmelden danach gefragt - egal mit welcher Rolle.

    Seit den Rechten nach Bereichen (#287) kann auch ein Konto mit der Rolle „Spieler“ einen
    Adminbereich haben (Freigabe, Vorstandsposten, Dolibarr-Funktion). Fragte der Login nur
    Admin-Rollen, käme so jemand nie zu einer bestätigten Sitzung (#348).
    """
    return user.get("mfa_enabled") is True


async def _create_mfa_login_challenge(db, user: dict, request: Request, client: str, *, remember: bool = True) -> dict:
    ticket = secrets.token_urlsafe(32)
    now = now_utc()
    user_agent, ip = _request_identity(request)
    # Eine neue Anmeldung auf demselben Gerät löst die offenen Abfragen dieses Kontos dort ab (#996): es gilt nur die
    # neueste. Anmeldungen auf anderen Geräten bleiben offen.
    await db.mfa_login_challenges.update_many(
        {"user_id": user["id"], "user_agent": user_agent, "ip": ip, "used": False},
        {"$set": {"used": True, "used_at": now, "invalidated_reason": "superseded"}},
    )
    await db.mfa_login_challenges.insert_one({
        "id": new_id(),
        "ticket_hash": hash_token(ticket),
        "user_id": user["id"],
        "client": client,
        "user_agent": user_agent,
        "ip": ip,
        "used": False,
        "attempts": 0,
        "remember": bool(remember),
        "created_at": now,
        "expires_at": now + timedelta(minutes=5),
    })
    return {"mfa_required": True, "mfa_ticket": ticket, "expires_in": 300}


async def _verify_mfa_code(db, user: dict, code: str) -> bool:
    """Jeder Code zählt genau einmal (#1032) - auch wenn zwei Anmeldungen gleichzeitig denselben schicken.

    Beides entscheidet ein bedingtes Schreiben in der Datenbank, nicht der vorher gelesene Stand: ein Code aus der
    App nur, wenn sein Zeitfenster neuer ist als das zuletzt verbrauchte, ein Wiederherstellungscode nur, wenn sein
    Hash noch in der Liste steht.
    """
    normalized = str(code or "").replace("-", "").replace(" ", "").upper()
    secret = decrypt_secret(user.get("mfa_secret"))
    counter = matching_totp_counter(secret, normalized) if secret else None
    if counter is not None:
        claimed = await db.users.update_one(
            {"id": user["id"], "$or": [
                {"mfa_totp_last_counter": {"$exists": False}},
                {"mfa_totp_last_counter": {"$lt": counter}},
            ]},
            {"$set": {"mfa_totp_last_counter": counter}},
        )
        return claimed.modified_count == 1
    recovery_hash = hash_token(normalized)
    consumed = await db.users.update_one(
        {"id": user["id"], "mfa_recovery_code_hashes": recovery_hash},
        {"$pull": {"mfa_recovery_code_hashes": recovery_hash}},
    )
    return consumed.modified_count == 1


async def _security_audit(db, user_id: str, action: str, request: Request) -> None:
    user_agent, ip = _request_identity(request)
    await db.audit_logs.insert_one({
        "id": new_id(),
        "action": action,
        "actor_id": user_id,
        "target_type": "user",
        "target_id": user_id,
        "data": {"ip": ip, "user_agent": user_agent},
        "created_at": now_utc(),
    })


async def _store_session(
    db,
    user: dict,
    request: Request,
    *,
    token_id: str,
    family_id: str,
    record_id: str,
    expires_at: datetime,
    client: str | None = None,
    mfa_verified: bool = False,
    remember: bool = True,
) -> tuple[str, str]:
    refresh = create_refresh_token(user["id"], token_id, family_id, expires_at, mfa_verified=mfa_verified, remember=remember)
    access = create_access_token(
        user["id"], user["email"], user.get("role", "player"), token_id, family_id,
        mfa_verified=mfa_verified,
    )
    user_agent, ip = _request_identity(request)
    document = {
        "id": record_id,
        "jti": token_id,
        "family_id": family_id,
        "user_id": user["id"],
        "token_hash": hash_token(refresh),
        "revoked": False,
        "created_at": now_utc(),
        "expires_at": expires_at,
        "user_agent": user_agent,
        "ip": ip,
        "mfa_verified": bool(mfa_verified),
        "remember": bool(remember),
    }
    if client:
        document["client"] = client
    try:
        await db.refresh_tokens.insert_one(document)
    except DuplicateKeyError:
        existing = await db.refresh_tokens.find_one({"jti": token_id})
        if not existing or existing.get("token_hash") != document["token_hash"] or existing.get("revoked") is True:
            raise HTTPException(status_code=401, detail="Invalid refresh token")
    await _touch_auth_session(
        db,
        user_id=user["id"],
        family_id=family_id,
        token_id=token_id,
        expires_at=expires_at,
        user_agent=user_agent,
        ip=ip,
        client=client,
        device=_device_identity(request),
    )
    return access, refresh


async def _issue_tokens(
    db,
    user: dict,
    request: Request,
    *,
    client: str | None = None,
    mfa_verified: bool = False,
    remember: bool = True,
) -> tuple[str, str]:
    token_id = secrets.token_urlsafe(24)
    return await _store_session(
        db,
        user,
        request,
        token_id=token_id,
        family_id=token_id,
        record_id=new_id(),
        expires_at=refresh_expires_at(remember),
        client=client,
        mfa_verified=mfa_verified,
        remember=remember,
    )


async def _issue_session(db, response: Response, user: dict, request: Request, *, mfa_verified: bool = False, remember: bool = True):
    access, refresh = await _issue_tokens(db, user, request, mfa_verified=mfa_verified, remember=remember)
    set_auth_cookies(response, access, refresh, remember=remember)
    return access, refresh


async def with_areas(user: dict) -> dict:
    """Die Bereiche einer Person (#287) für Web und App – ohne interne Felder."""
    from services.permissions import areas_for

    doc = dict(user)
    doc["areas"] = sorted(await areas_for(user))
    # Captain einer externen Serie (#1749): öffnet „Mein Dienst“ und die Seite der Saison - nur zum Anzeigen, die Routen
    # prüfen selbst (``require_series_editor``).
    from services.reference_series_access import has_captain_series

    doc["has_series_captain"] = await has_captain_series(get_db(), user)
    # Zuständig in einer Liga (#2203): öffnet „Mein Dienst“ und die Liga-Seiten - die Routen prüfen selbst.
    from services.league_permissions import has_league_duty

    doc["has_league_staff"] = await has_league_duty(get_db(), user)
    # Im Dienstplan eingeteilt (#2635) oder zu Schicht-Wünschen gefragt (#2718): öffnet „Mein Dienst“ - auch für Community-Konten
    # ohne Bereich. Der Dienst-Weg prüft selbst.
    from services.duty_shift_wishes import has_duty_or_invite

    doc["has_duty_roster"] = await has_duty_or_invite(get_db(), user)
    # Zwei-Faktor im Adminbereich Pflicht oder nur empfohlen (#2954) - auch gleich nach dem Login, ohne ``/me``.
    from services.admin_mfa_policy import refresh as admin_mfa_enforced

    doc["admin_mfa_enforced"] = await admin_mfa_enforced(get_db())
    doc.pop("_areas", None)
    return doc


def _public_user(user: dict) -> dict:
    doc = strip_private(dict(user))
    privacy_version = os.environ.get("PRIVACY_POLICY_VERSION", "2026-08-26")
    terms_version = os.environ.get("TERMS_VERSION", "2026-08-26")
    doc["consent_required"] = bool(
        doc.get("accepted_privacy") is not True
        or doc.get("accepted_terms") is not True
        or doc.get("privacy_policy_version") != privacy_version
        or doc.get("terms_version") != terms_version
    )
    doc["required_privacy_policy_version"] = privacy_version
    doc["required_terms_version"] = terms_version
    # Benutzername selbst gewählt? (#2700) - ``/auth/me`` klärt dazu den offenen Fall mit der Einwilligung aus der Anlage.
    doc.update(username_state(doc))
    return doc


async def _attach_membership(user: dict) -> dict:
    db = get_db()
    membership = await db.memberships.find_one({"user_id": user["id"]}, {"_id": 0})
    user["membership"] = membership
    user["is_club_member"] = bool(membership and membership.get("member_status") in ("active", "honorary"))
    if user["is_club_member"]:
        user["user_type"] = "club_member"
    elif not user.get("user_type"):
        user["user_type"] = "community_user"
    # Löwen-Rahmen im Kopf (#2753): auch die Antworten der Anmeldung (Passwort, MFA, Passkey, Google, Registrierung)
    # tragen Level und Prestige - sonst zeigt der Ring bis zum nächsten /auth/me ein falsches Level.
    user["achievement_level"] = await own_frame_level(db, user["id"])
    return user


async def _issue_mobile_session(db, user: dict, request: Request, *, mfa_verified: bool = False, remember: bool = True) -> tuple[str, str]:
    """Eine App-Sitzung (#942): „Angemeldet bleiben“ zählt auch in der App (sonst 24 h statt 90 Tage), und meldet sich
    dasselbe Gerät neu an, schließt das die alte Sitzung dieses Geräts - die Liste zeigt dann nicht mehr je Tag eine neue."""
    device_id = _device_identity(request).get("device_id")
    if device_id:
        stale = await db.auth_sessions.find(
            {"user_id": user["id"], "client": "mobile", "device_id": device_id, "revoked": {"$ne": True}},
            {"_id": 0, "family_id": 1},
        ).to_list(50)
        for row in stale:
            if row.get("family_id"):
                await _revoke_refresh_family(db, user["id"], row["family_id"], "device_relogin")
    tokens = await _issue_tokens(db, user, request, client="mobile", mfa_verified=mfa_verified, remember=remember)
    # App-Nutzer: eine Anmeldung in der App ist ein Tag mit der App.
    from services.achievement_triggers import note_app_day
    await note_app_day(user.get("id"))
    return tokens


def _ua_fingerprint(user_agent: str) -> tuple[str, str]:
    """Coarse browser+OS fingerprint so minor UA mutations (Chrome UA reduction,
    proxy rewrites) don't break the benign-refresh grace, while a different
    browser/OS still counts as a different client."""
    ua = (user_agent or "").lower()
    browser = next((b for b in ("edg/", "opr/", "fxios", "firefox", "crios", "chrome", "safari") if b in ua), None)
    os_name = next((o for o in ("windows", "android", "iphone", "ipad", "mac os", "linux") if o in ua), None)
    if not browser and not os_name:
        return (ua, "")
    return (browser or "", os_name or "")


def _within_rotation_grace(stored: dict, now: datetime, user_agent: str, device_id: str | None = None) -> bool:
    """Benign concurrent-refresh detection.

    A refresh token that was JUST rotated (within the grace window) by the SAME
    client (identical user agent) and has a recorded replacement is a normal
    concurrent/duplicate refresh (React StrictMode double-effects, parallel
    first-load requests, quick retries). We must NOT treat this as token theft,
    otherwise the whole session family gets revoked and the user is logged out
    immediately after login.

    Genuine reuse (a token replayed long after rotation, from a different
    client, or one that was revoked for any reason other than a clean rotation)
    still falls through to revocation.
    """
    if stored.get("revocation_reason") not in (None, "rotated"):
        return False
    rotated_at = as_utc_datetime(stored.get("rotated_at"))
    # Dasselbe Gerät der App (#942) bekommt das längere Fenster - eine fremde Wiederholung hat die Kennung nicht.
    same_device = bool(device_id) and stored.get("rotation_device_id") == device_id
    grace = DEVICE_REPLAY_GRACE_SECONDS if same_device else REFRESH_REPLAY_GRACE_SECONDS
    if not rotated_at or now - rotated_at > timedelta(seconds=grace):
        return False
    if _ua_fingerprint(stored.get("rotation_user_agent")) != _ua_fingerprint(user_agent):
        return False
    return bool(
        stored.get("replacement_jti")
        and stored.get("replacement_id")
        and stored.get("replacement_expires_at")
    )


async def _touch_auth_session(
    db,
    *,
    user_id: str,
    family_id: str,
    token_id: str,
    expires_at: datetime,
    user_agent: str,
    ip: str,
    client: str | None = None,
    device: dict | None = None,
) -> None:
    """Keep one device/session document per refresh-token family."""
    update = {
        "user_id": user_id,
        "current_jti": token_id,
        "last_active": now_utc(),
        "expires_at": expires_at,
        "user_agent": user_agent,
        "ip": ip,
    }
    if client:
        update["client"] = client
    for key in ("device_id", "device_name"):
        if device and device.get(key):
            update[key] = device[key]
    try:
        await db.auth_sessions.update_one(
            {"family_id": family_id},
            {
                "$set": update,
                "$setOnInsert": {
                    "id": new_id(),
                    "family_id": family_id,
                    "created_at": now_utc(),
                    "revoked": False,
                },
            },
            upsert=True,
        )
    except DuplicateKeyError:
        await db.auth_sessions.update_one({"family_id": family_id}, {"$set": update})


async def _revoke_refresh_family(db, user_id: str, family_id: str, reason: str):
    # Abmelden (#1163): die Browser-Benachrichtigungen dieser Sitzung enden mit ihr.
    from services.web_push import forget_session

    await forget_session(db, user_id, family_id)
    await db.refresh_tokens.update_many(
        {"user_id": user_id, "$or": [{"family_id": family_id}, {"jti": family_id}]},
        {"$set": {
            "revoked": True,
            "revoked_at": now_utc(),
            "revocation_reason": reason,
        }},
    )
    await db.auth_sessions.update_many(
        {"user_id": user_id, "family_id": family_id, "revoked": {"$ne": True}},
        {"$set": {
            "revoked": True,
            "revoked_at": now_utc(),
            "revocation_reason": reason,
        }},
    )


async def _revoke_all_auth_sessions(db, user_id: str, reason: str, *, exclude_family: str | None = None):
    # Browser-Benachrichtigungen (#1163): enden die Sitzungen, enden auch ihre Browser-Anmeldungen.
    from services.web_push import forget_other_sessions

    await forget_other_sessions(db, user_id, exclude_family)
    query = {"user_id": user_id, "revoked": {"$ne": True}}
    if exclude_family:
        query["family_id"] = {"$ne": exclude_family}
    await db.auth_sessions.update_many(
        query,
        {"$set": {"revoked": True, "revoked_at": now_utc(), "revocation_reason": reason}},
    )


async def _rotate_session(
    db,
    token: str,
    request: Request,
    *,
    client: str | None = None,
) -> tuple[dict, str, str]:
    payload = _decode(token)
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    token_id = payload.get("jti")
    user_id = payload.get("sub")
    if not token_id or not user_id:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    now = datetime.now(timezone.utc)
    family_id = payload.get("fid") or token_id
    replacement_jti = secrets.token_urlsafe(24)
    replacement_id = new_id()
    remember = token_remembers(payload)
    replacement_expires_at = refresh_expires_at(remember)
    user_agent, ip = _request_identity(request)
    device_id = _device_identity(request).get("device_id")
    stored = await db.refresh_tokens.find_one_and_update(
        {
            "jti": token_id,
            "token_hash": hash_token(token),
            "revoked": {"$ne": True},
        },
        {"$set": {
            "revoked": True,
            "rotated_at": now,
            "revocation_reason": "rotated",
            "family_id": family_id,
            "replacement_jti": replacement_jti,
            "replacement_id": replacement_id,
            "replacement_expires_at": replacement_expires_at,
            "rotation_user_agent": user_agent,
            "rotation_ip": ip,
            "rotation_device_id": device_id,
        }},
        return_document=ReturnDocument.BEFORE,
    )

    if stored is None:
        stored = await db.refresh_tokens.find_one({
            "jti": token_id,
            "token_hash": hash_token(token),
        })
        if not stored or not _within_rotation_grace(stored, now, user_agent, device_id):
            await _revoke_refresh_family(db, user_id, family_id, "refresh_reuse")
            raise HTTPException(status_code=401, detail="Invalid refresh token")
        replacement_jti = stored.get("replacement_jti")
        replacement_id = stored.get("replacement_id")
        replacement_expires_at = as_utc_datetime(stored.get("replacement_expires_at"))
        if not replacement_jti or not replacement_id or not replacement_expires_at:
            await _revoke_refresh_family(db, user_id, family_id, "incomplete_rotation")
            raise HTTPException(status_code=401, detail="Invalid refresh token")

    user = _eligible_session_user(await db.users.find_one({"id": user_id}))
    access, refresh = await _store_session(
        db,
        user,
        request,
        token_id=replacement_jti,
        family_id=family_id,
        record_id=replacement_id,
        expires_at=replacement_expires_at,
        client=client,
        mfa_verified=bool(payload.get("mfa")),
        remember=remember,
    )
    return user, access, refresh


async def _refresh_mobile_session(db, token: str, request: Request) -> tuple[dict, str, str]:
    user, access, refresh = await _rotate_session(db, token, request, client="mobile")
    # App-Nutzer: erneuert die App ihre Sitzung, wird sie gerade benutzt.
    from services.achievement_triggers import note_app_day
    await note_app_day((user or {}).get("id"))
    return user, access, refresh


async def _revoke_refresh(db, token: str):
    try:
        payload = _decode(token)
    except HTTPException:
        return
    token_id = payload.get("jti")
    if not token_id:
        return
    await db.refresh_tokens.update_one(
        {"jti": token_id, "token_hash": hash_token(token)},
        {"$set": {"revoked": True, "revoked_at": now_utc()}},
    )
    # A logout ends the whole device session (family), so lingering access
    # tokens bound to this family die immediately too.
    user_id = payload.get("sub")
    family_id = payload.get("fid") or token_id
    if user_id:
        await _revoke_refresh_family(db, user_id, family_id, "logout")


async def _registration_is_spam(request: Request, body: UserRegister, email: str, username: str, *, client: str) -> bool:
    """Spamschutz (#2067): sicher ein Bot heißt still verwerfen - die Antwort gleicht einer gelungenen Registrierung.

    Ein nur verdächtiger Benutzername wird angenommen und gezählt: lieber ein Konto zu viel als ein Mensch ausgesperrt.
    Die App (``client="app"``) schickt noch kein Formular-Token; ein mitgeschicktes wird trotzdem geprüft."""
    from services import spam_guard

    verdict = await spam_guard.screen(request, "register", token=body.form_token, honeypot=body.hp_fax,
                                      turnstile_token=body.turnstile_token, email=email, fields={"username": username},
                                      client=client)
    return verdict.dropped


async def _recovery_is_spam(request: Request, body: ForgotPasswordBody, form: str, email: str) -> bool:
    """„Passwort vergessen“ und „erneut senden“: Website und App teilen die Adresse, darum ist das Token freiwillig -
    Limits je IP und E-Mail gelten immer, ein ausgefülltes unsichtbares Feld oder ein falsches Token verwirft still."""
    from services import spam_guard

    verdict = await spam_guard.screen(request, form, token=body.form_token, honeypot=body.hp_fax, email=email,
                                      client="shared")
    return verdict.dropped


@router.post("/register")
async def register(body: UserRegister, request: Request, response: Response):
    db = get_db()
    auth_settings = await load_auth_settings(db)
    await _enforce_register_ip_limit(request, auth_settings)
    if not auth_settings["registration_enabled"]:
        raise HTTPException(status_code=403, detail="Die Registrierung ist derzeit deaktiviert.")
    if not body.accept_privacy or not body.accept_terms:
        raise HTTPException(status_code=400, detail="Datenschutz und Nutzungsbedingungen müssen akzeptiert werden.")
    email = body.email.lower().strip()
    username = body.username.strip()
    if await _registration_is_spam(request, body, email, username, client="web"):
        return {"verification_required": True, "email": email}
    if await db.users.find_one({"email": email}):
        raise HTTPException(status_code=409, detail="E-Mail bereits registriert")
    if await username_taken(db, username):
        raise HTTPException(status_code=409, detail="Benutzername bereits vergeben")
    if username_reserved(username):
        raise HTTPException(status_code=409, detail=USERNAME_RESERVED)
    user_id = new_id()
    # Wortfilter (#417): ein gesperrtes Wort im Benutzernamen kommt gar nicht erst ins System.
    from services import word_filter
    await word_filter.screen_field(db, username, kind="username", user_id=user_id, ref_id=user_id)
    user_doc = {
        "id": user_id,
        "email": email,
        **username_fields(username),
        # Selbst gewählt (#2700): der Name steht bei Turnieren, Teams und Ranglisten immer da.
        "username_chosen": True,
        **password_fields(body.password),
        "display_name": username,
        "avatar_url": None, "banner_url": None,
        "role": "player",
        "roles": ["player"],
        "user_type": "community_user",
        "is_club_member": False,
        "discord_name": body.discord_name, "discord_id": None,
        "switch_code": None, "steam_id": None, "epic_id": None,
        "psn_id": None, "xbox_id": None, "riot_id": None,
        "faceit_handle": None, "startgg_handle": None, "roblox_handle": None, "osu_handle": None, "lichess_handle": None, "github_handle": None, "kick_handle": None, "reddit_handle": None, "spotify_handle": None,
        "threads_handle": None, "facebook_handle": None, "linkedin_handle": None, "snapchat_handle": None, "pinterest_handle": None, "telegram_handle": None, "wargaming_handle": None, "bungie_handle": None, "mastodon_handle": None, "bluesky_handle": None,
        "twitch_handle": None, "youtube_handle": None, "tiktok_handle": None,
        "instagram_handle": None, "x_handle": None, "nintendo_fc": None,
        "ea_id": None, "battlenet_id": None, "website": None,
        "country": None, "state": None, "city": None,
        "first_name": None, "last_name": None, "nickname": None,
        "birth_date": body.birth_date,
        "gender": body.gender,
        "favorite_games": [],
        "main_platform": None, "preferred_role": None, "input_device": None,
        "privacy_public_profile": False,
        "profile_visibility": {},
        "dm_privacy": "everyone",
        "bio": None,
        "is_active": True, "is_banned": False, "email_verified": False,
        "accepted_privacy": body.accept_privacy,
        "accepted_terms": body.accept_terms,
        "newsletter_consent": body.newsletter_consent,
        # Neue Konten starten mit der Stufe „Alles“ (#1204), News & Events ohne Newsletter-Haken nur in der Glocke.
        "notification_preferences": new_account_preferences(bool(body.newsletter_consent)),
        "privacy_policy_version": os.environ.get("PRIVACY_POLICY_VERSION", "2026-08-26"),
        "terms_version": os.environ.get("TERMS_VERSION", "2026-08-26"),
        "password_login_available": True,
        # Rundgang (#2690): neue Konten sehen ihn nach der ersten Anmeldung von selbst.
        **onboarding_fields(),
        "created_at": now_utc().isoformat(),
        "updated_at": now_utc().isoformat(),
    }
    # Ziel nach der Mail-Bestätigung (#1225): nur ein Pfad auf dieser Website; ein fremdes Ziel wird verworfen.
    signup_next = safe_next_path(body.next)
    if signup_next:
        user_doc["signup_next"] = signup_next
    await _insert_new_user(db, user_doc)
    await _record_registration_consents(
        db, user_id, privacy=body.accept_privacy, terms=body.accept_terms,
        newsletter=body.newsletter_consent, source="web_registration",
    )
    await _send_email_verification(db, user_doc)
    return {"verification_required": True, "email": email}


@router.post("/login")
async def login(body: UserLogin, request: Request, response: Response):
    db = get_db()
    auth_settings = await load_auth_settings(db)
    if not auth_settings["password_login_enabled"]:
        raise HTTPException(status_code=403, detail="Die Anmeldung mit E-Mail und Passwort ist derzeit deaktiviert.")
    # Je Adresse (#1510): bremst, bevor ein Passwort geprüft wird - auch über viele verschiedene E-Mails hinweg.
    # Viele Geräte hinter einem Anschluss (Vereinsabend, Hallen-WLAN): Wert in der Verwaltung einstellbar (#1802).
    await _enforce_login_ip_limit(request, auth_settings)
    email = body.email.lower().strip()
    identifier = _client_identifier(request, email)
    await _check_brute_force(db, identifier)

    user = await db.users.find_one({"email": email})
    # Erst das Passwort (#1510): jede abgelehnte Anmeldung antwortet gleich, egal in welchem Zustand das Konto ist.
    if not await verify_and_upgrade_password(db, user, body.password):
        await _record_failed(db, identifier)
        raise HTTPException(status_code=401, detail="Ungültige Zugangsdaten")
    if user.get("password_setup_required"):
        await _record_failed(db, identifier)
        raise HTTPException(status_code=403, detail="Bitte zuerst den Einladungslink verwenden und ein Passwort erstellen.")
    if user.get("is_active") is False:
        raise HTTPException(status_code=403, detail="Konto deaktiviert", headers=ACCOUNT_INACTIVE)
    if user.get("is_banned"):
        raise HTTPException(status_code=403, detail="Konto gesperrt", headers=ACCOUNT_BANNED)
    if user.get("email_verified") is False:
        raise HTTPException(
            status_code=403,
            detail="E-Mail-Adresse noch nicht bestätigt. Bitte fordere einen Bestätigungslink an. Das ist auch für bestehende Konten erforderlich.",
            headers={"X-Auth-Error": "email_verification_required"},
        )

    await _clear_failed(db, identifier)
    if _requires_admin_mfa(user):
        return await _create_mfa_login_challenge(db, user, request, "web", remember=body.remember)
    await _issue_session(db, response, user, request, remember=body.remember)
    user = _public_user(user)
    # Attach membership for instant UI gating
    await _attach_membership(user)
    return user


async def _resolve_google_identity(credential: str, client_id: str) -> dict:
    try:
        return await run_in_threadpool(verify_google_credential, credential, client_id)
    except GoogleIdentityError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc



async def _insert_new_user(db, user_doc: dict) -> None:
    """Ein neues Konto schreiben. Kam eine gleichzeitige Anmeldung mit derselben E-Mail oder demselben Namen (auch in
    anderer Schreibweise, ``username_lower``) zuvor, sagen die eindeutigen Indizes nein - 409 wie bei der Prüfung davor."""
    try:
        await db.users.insert_one(user_doc)
    except DuplicateKeyError as exc:
        user_doc.pop("_id", None)
        pattern = (getattr(exc, "details", None) or {}).get("keyPattern") or {}
        on_email = "email" in pattern or "index: email_" in str(exc)
        raise HTTPException(status_code=409, detail="E-Mail bereits registriert" if on_email else "Benutzername bereits vergeben") from None


async def _neutral_username(db) -> str:
    """Ein freier neutraler Benutzername („Loewe1234“, #2700) - nach einigen belegten Versuchen mit mehr Ziffern."""
    for _ in range(20):
        candidate = neutral_username()
        if not await username_taken(db, candidate):
            return candidate
    while True:
        candidate = f"{neutral_username()}{secrets.randbelow(900) + 100}"
        if not await username_taken(db, candidate):
            return candidate


async def _google_names(db, name: str | None, email: str) -> tuple[str, str | None]:
    """Benutzername und Anzeigename für ein neues Google-Konto (#2126, #2700). Der Benutzername ist immer sichtbar - darum
    nie aus dem Klarnamen oder der E-Mail, sondern ein neutraler Vorschlag, den die Person beim ersten Anmelden wählt oder
    bestätigt (``username_chosen``). Der Name von Google wird der Anzeigename; er steht nur bei öffentlichem Profil. Ein
    Treffer im Wortfilter weist sie nicht ab, sondern nimmt den neutralen Namen auch als Anzeigenamen."""
    from services import word_filter
    username = await _neutral_username(db)
    verdict = await word_filter.check_text(db, name or "")
    if name and verdict["action"] != "hold":
        return username, name
    return username, username


def _google_user_doc(email: str, name: str, picture: str | None, google_id: str | None, username: str) -> dict:
    display = (name or username).strip() or username
    ts = now_utc().isoformat()
    return {
        "id": new_id(),
        "email": email,
        **username_fields(username),
        # Random unusable password; the account signs in via Google (or via reset).
        **password_fields(secrets.token_urlsafe(32)),
        "display_name": display,
        "avatar_url": picture or None, "banner_url": None,
        "role": "player", "roles": ["player"], "user_type": "community_user",
        "is_club_member": False,
        "auth_provider": "google", "google_id": google_id,
        "google_email": email, "google_linked": True,
        # Der Vorschlag ist noch nicht gewählt (#2700): beim ersten Anmelden wählen oder bestätigen.
        "username_chosen": False,
        "discord_name": None, "discord_id": None,
        "switch_code": None, "steam_id": None, "epic_id": None,
        "psn_id": None, "xbox_id": None, "riot_id": None,
        "faceit_handle": None, "startgg_handle": None, "roblox_handle": None, "osu_handle": None, "lichess_handle": None, "github_handle": None, "kick_handle": None, "reddit_handle": None, "spotify_handle": None,
        "threads_handle": None, "facebook_handle": None, "linkedin_handle": None, "snapchat_handle": None, "pinterest_handle": None, "telegram_handle": None, "wargaming_handle": None, "bungie_handle": None, "mastodon_handle": None, "bluesky_handle": None,
        "twitch_handle": None, "youtube_handle": None, "tiktok_handle": None,
        "instagram_handle": None, "x_handle": None, "nintendo_fc": None,
        "ea_id": None, "battlenet_id": None, "website": None,
        "country": None, "state": None, "city": None,
        "first_name": None, "last_name": None, "nickname": None,
        "birth_date": None, "gender": None, "favorite_games": [],
        "main_platform": None, "preferred_role": None, "input_device": None,
        "privacy_public_profile": False, "profile_visibility": {}, "dm_privacy": "everyone",
        "bio": None,
        "is_active": True, "is_banned": False, "email_verified": True,
        "accepted_privacy": False, "accepted_terms": False, "newsletter_consent": False,
        # Stufe „Alles“ (#1204); News & Events ohne Newsletter-Haken nur in der Glocke - google_session setzt es mit dem Haken neu.
        "notification_preferences": new_account_preferences(False),
        "password_setup_required": False, "password_login_available": False,
        "created_at": ts, "updated_at": ts,
    }


@router.post("/google/session")
async def google_session(body: GoogleCredentialBody, request: Request, response: Response):
    """Verify a Google ID token and issue an application-owned session."""
    await enforce_rate_limit(request, "auth:google:ip", limit=30, window_seconds=3600)
    db = get_db()
    settings = await load_auth_settings(db)
    if not settings["google_login_enabled"]:
        raise HTTPException(status_code=403, detail="Anmelden mit Google ist derzeit deaktiviert.")
    data = await _resolve_google_identity(body.credential, settings["google_client_id"])
    email = (data.get("email") or "").lower().strip()
    if not email:
        raise HTTPException(status_code=400, detail="Keine E-Mail von Google erhalten")

    google_id = data.get("id")
    user = await db.users.find_one({"google_id": google_id})
    created = False
    if not user:
        existing_email = await db.users.find_one({"email": email})
        if existing_email:
            raise HTTPException(
                status_code=409,
                detail="Für diese E-Mail existiert bereits ein Konto. Bitte dort anmelden und Google im Profil verknüpfen.",
            )
        if body.intent != "register":
            raise HTTPException(status_code=409, detail="Noch kein Google-Konto vorhanden. Bitte zuerst registrieren.")
        if not settings["registration_enabled"] or not settings["google_registration_enabled"]:
            raise HTTPException(status_code=403, detail="Die Registrierung mit Google ist derzeit deaktiviert.")
        if not body.accept_privacy or not body.accept_terms:
            raise HTTPException(status_code=400, detail="Datenschutz und Nutzungsbedingungen müssen akzeptiert werden.")
        # Schreibpause fürs Backup (#1009): Die Route ist für das Anmelden ausgenommen, ein neues Konto ist aber ein
        # Schreibvorgang - dieselbe Antwort „gleich wieder da“ wie überall. Anmelden mit Google bleibt frei.
        pause = await maintenance.active_state(db)
        if pause:
            status_code, content, headers = maintenance.response_parts(pause)
            return JSONResponse(status_code=status_code, content=content, headers=headers)
        username, display_name = await _google_names(db, data.get("name"), email)
        user = _google_user_doc(email, display_name, data.get("picture"), google_id, username)
        user.update({
            "accepted_privacy": True,
            "accepted_terms": True,
            "newsletter_consent": body.newsletter_consent,
            "notification_preferences": new_account_preferences(bool(body.newsletter_consent)),
            "privacy_policy_version": os.environ.get("PRIVACY_POLICY_VERSION", "2026-08-26"),
            "terms_version": os.environ.get("TERMS_VERSION", "2026-08-26"),
            # Rundgang (#2690): neue Konten sehen ihn nach der ersten Anmeldung von selbst.
            **onboarding_fields(),
        })
        await _insert_new_user(db, user)
        await _record_registration_consents(
            db, user["id"], privacy=True, terms=True,
            newsletter=body.newsletter_consent, source="google_registration",
        )
        created = True
        await send_template("registration", email, display_name=user["display_name"])
    else:
        updates = {
            "google_linked": True,
            "google_email": email,
            "updated_at": now_utc().isoformat(),
        }
        if not user.get("avatar_url") and data.get("picture"):
            updates["avatar_url"] = data["picture"]
        await db.users.update_one({"id": user["id"]}, {"$set": updates})
        user = {**user, **updates}

    if user.get("is_active") is False:
        raise HTTPException(status_code=403, detail="Konto deaktiviert", headers=ACCOUNT_INACTIVE)
    if user.get("is_banned"):
        raise HTTPException(status_code=403, detail="Konto gesperrt", headers=ACCOUNT_BANNED)

    if _requires_admin_mfa(user):
        return await _create_mfa_login_challenge(db, user, request, "web", remember=body.remember)
    await _issue_session(db, response, user, request, remember=body.remember)
    public = _public_user(user)
    await _attach_membership(public)
    public["_created"] = created
    return public


@router.post("/google/link")
async def google_link(body: GoogleCredentialBody, request: Request, user: dict = Depends(get_current_user)):
    """Link a Google identity to the CURRENTLY authenticated local account.

    Secure account linking: requires an active session, re-verifies the Google
    identity server-side and refuses to hijack a Google account or email that
    already belongs to another user.
    """
    await enforce_rate_limit(request, "auth:google-link:ip", limit=30, window_seconds=3600)
    db = get_db()
    settings = await load_auth_settings(db)
    if not settings["google_linking_enabled"]:
        raise HTTPException(status_code=403, detail="Google-Verknüpfung ist derzeit deaktiviert.")
    data = await _resolve_google_identity(body.credential, settings["google_client_id"])
    google_id = data.get("id")
    google_email = (data.get("email") or "").lower().strip()
    if not google_id or not google_email:
        raise HTTPException(status_code=400, detail="Keine gültigen Google-Daten erhalten")
    if google_email != str(user.get("email") or "").lower().strip():
        raise HTTPException(status_code=409, detail="Das Google-Konto muss dieselbe E-Mail-Adresse verwenden.")

    existing_by_google = await db.users.find_one({"google_id": google_id})
    if existing_by_google and existing_by_google["id"] != user["id"]:
        raise HTTPException(status_code=409, detail="Dieses Google-Konto ist bereits mit einem anderen Konto verknüpft.")
    existing_by_email = await db.users.find_one({"email": google_email})
    if existing_by_email and existing_by_email["id"] != user["id"]:
        raise HTTPException(status_code=409, detail="Diese Google-E-Mail gehört bereits zu einem anderen Konto.")

    updates = {
        "google_id": google_id,
        "google_email": google_email,
        "google_linked": True,
        "auth_provider": "hybrid" if user.get("password_login_available", True) else "google",
        "email_verified": True,
        "updated_at": now_utc().isoformat(),
    }
    # Google belegt das Postfach - eine Bestätigung von Hand (#2880) ist damit überholt.
    await db.users.update_one({"id": user["id"]}, {"$set": updates, "$unset": {"email_verified_manually": ""}})
    return {"ok": True, "google_email": google_email}


@router.post("/google/unlink")
async def google_unlink(user: dict = Depends(get_current_user)):
    """Remove the Google link from the current account (blocked for Google-only accounts to avoid lockout)."""
    db = get_db()
    full = await db.users.find_one({"id": user["id"]})
    if not full:
        raise HTTPException(status_code=404, detail="Konto nicht gefunden")
    if not full.get("password_login_available", full.get("auth_provider") != "google"):
        raise HTTPException(
            status_code=400,
            detail="Dieses Konto meldet sich nur mit Google an. Setze zuerst über \"Passwort vergessen\" ein Passwort, dann kannst du Google trennen.",
        )
    await db.users.update_one(
        {"id": user["id"]},
        {"$set": {"google_id": None, "google_email": None, "google_linked": False, "updated_at": now_utc().isoformat()}},
    )
    return {"ok": True}


@router.post("/mobile/register")
async def mobile_register(body: UserRegister, request: Request):
    db = get_db()
    auth_settings = await load_auth_settings(db)
    await _enforce_register_ip_limit(request, auth_settings)
    if not auth_settings["registration_enabled"]:
        raise HTTPException(status_code=403, detail="Die Registrierung ist derzeit deaktiviert.")
    if not body.accept_privacy or not body.accept_terms:
        raise HTTPException(status_code=400, detail="Datenschutz und Nutzungsbedingungen müssen akzeptiert werden.")
    email = body.email.lower().strip()
    username = body.username.strip()
    if await _registration_is_spam(request, body, email, username, client="app"):
        return {"verification_required": True, "email": email}
    if await db.users.find_one({"email": email}):
        raise HTTPException(status_code=409, detail="E-Mail bereits registriert")
    if await username_taken(db, username):
        raise HTTPException(status_code=409, detail="Benutzername bereits vergeben")
    if username_reserved(username):
        raise HTTPException(status_code=409, detail=USERNAME_RESERVED)
    user_id = new_id()
    # Wortfilter (#417, #2126): dieselbe Prüfung wie bei der Registrierung im Web.
    from services import word_filter
    await word_filter.screen_field(db, username, kind="username", user_id=user_id, ref_id=user_id)
    user_doc = {
        "id": user_id,
        "email": email,
        **username_fields(username),
        # Selbst gewählt (#2700): der Name steht bei Turnieren, Teams und Ranglisten immer da.
        "username_chosen": True,
        **password_fields(body.password),
        "display_name": username,
        "avatar_url": None, "banner_url": None,
        "role": "player",
        "roles": ["player"],
        "user_type": "community_user",
        "is_club_member": False,
        "discord_name": body.discord_name, "discord_id": None,
        "switch_code": None, "steam_id": None, "epic_id": None,
        "psn_id": None, "xbox_id": None, "riot_id": None,
        "faceit_handle": None, "startgg_handle": None, "roblox_handle": None, "osu_handle": None, "lichess_handle": None, "github_handle": None, "kick_handle": None, "reddit_handle": None, "spotify_handle": None,
        "threads_handle": None, "facebook_handle": None, "linkedin_handle": None, "snapchat_handle": None, "pinterest_handle": None, "telegram_handle": None, "wargaming_handle": None, "bungie_handle": None, "mastodon_handle": None, "bluesky_handle": None,
        "twitch_handle": None, "youtube_handle": None, "tiktok_handle": None,
        "instagram_handle": None, "x_handle": None,
        "nintendo_fc": None,
        "ea_id": None, "battlenet_id": None,
        "website": None,
        "country": None, "state": None, "city": None,
        "first_name": None, "last_name": None, "nickname": None,
        "birth_date": body.birth_date,
        "gender": body.gender,
        "favorite_games": [],
        "main_platform": None, "preferred_role": None, "input_device": None,
        "privacy_public_profile": False,
        "profile_visibility": {},
        "dm_privacy": "everyone",
        "bio": None,
        "is_active": True, "is_banned": False, "email_verified": False,
        "accepted_privacy": body.accept_privacy,
        "accepted_terms": body.accept_terms,
        "newsletter_consent": body.newsletter_consent,
        # Neue Konten starten mit der Stufe „Alles“ (#1204), News & Events ohne Newsletter-Haken nur in der Glocke.
        "notification_preferences": new_account_preferences(bool(body.newsletter_consent)),
        "privacy_policy_version": os.environ.get("PRIVACY_POLICY_VERSION", "2026-08-26"),
        "terms_version": os.environ.get("TERMS_VERSION", "2026-08-26"),
        "password_login_available": True,
        # Rundgang (#2690): auch in der App angelegte Konten sehen ihn bei der ersten Anmeldung im Web von selbst.
        **onboarding_fields(),
        "created_at": now_utc().isoformat(),
        "updated_at": now_utc().isoformat(),
    }
    await _insert_new_user(db, user_doc)
    await _record_registration_consents(
        db, user_doc["id"], privacy=body.accept_privacy, terms=body.accept_terms,
        newsletter=body.newsletter_consent, source="mobile_registration",
    )
    await _send_email_verification(db, user_doc)
    return {"verification_required": True, "email": email}


@router.post("/mobile/login")
async def mobile_login(body: UserLogin, request: Request):
    db = get_db()
    auth_settings = await load_auth_settings(db)
    if not auth_settings["password_login_enabled"]:
        raise HTTPException(status_code=403, detail="Die Anmeldung mit E-Mail und Passwort ist derzeit deaktiviert.")
    # Je Adresse (#1510): bremst, bevor ein Passwort geprüft wird - auch über viele verschiedene E-Mails hinweg.
    # Viele Geräte hinter einem Anschluss (Vereinsabend, Hallen-WLAN): Wert in der Verwaltung einstellbar (#1802).
    await _enforce_login_ip_limit(request, auth_settings)
    email = body.email.lower().strip()
    identifier = _client_identifier(request, email)
    await _check_brute_force(db, identifier)

    user = await db.users.find_one({"email": email})
    # Erst das Passwort (#1510): jede abgelehnte Anmeldung antwortet gleich, egal in welchem Zustand das Konto ist.
    if not await verify_and_upgrade_password(db, user, body.password):
        await _record_failed(db, identifier)
        raise HTTPException(status_code=401, detail="Ungültige Zugangsdaten")
    if user.get("password_setup_required"):
        await _record_failed(db, identifier)
        raise HTTPException(status_code=403, detail="Bitte zuerst den Einladungslink verwenden und ein Passwort erstellen.")
    if user.get("is_active") is False:
        raise HTTPException(status_code=403, detail="Konto deaktiviert", headers=ACCOUNT_INACTIVE)
    if user.get("is_banned"):
        raise HTTPException(status_code=403, detail="Konto gesperrt", headers=ACCOUNT_BANNED)
    if user.get("email_verified") is False:
        raise HTTPException(
            status_code=403,
            detail="E-Mail-Adresse noch nicht bestätigt. Bitte fordere einen Bestätigungslink an. Das ist auch für bestehende Konten erforderlich.",
            headers={"X-Auth-Error": "email_verification_required"},
        )

    await _clear_failed(db, identifier)
    if _requires_admin_mfa(user):
        return await _create_mfa_login_challenge(db, user, request, "mobile", remember=body.remember)
    access, refresh = await _issue_mobile_session(db, user, request, remember=body.remember)
    public = _public_user(user)
    await _attach_membership(public)
    return {"user": public, "access_token": access, "refresh_token": refresh, "token_type": "bearer",
            "passkey_ticket": await _passkey_enroll_ticket(db, user["id"])}


async def _passkey_enroll_ticket(db, user_id: str) -> str | None:
    """Gerade mit Passwort angemeldet (#919): die App darf ohne neue Passworteingabe einen Passkey anlegen."""
    from services.passkey_config import issue_enroll_ticket

    try:
        return await issue_enroll_ticket(db, user_id)
    except Exception:  # noqa: BLE001 - ohne Ticket fragt die App beim Anlegen nach dem Passwort
        logger.debug("Passkey-Ticket nicht ausgestellt", exc_info=True)
        return None


@router.post("/mobile/refresh")
async def mobile_refresh(body: MobileRefreshBody, request: Request):
    db = get_db()
    user, access, refresh = await _refresh_mobile_session(db, body.refresh_token, request)
    user = _public_user(user)
    await _attach_membership(user)
    return {"user": user, "access_token": access, "refresh_token": refresh, "token_type": "bearer"}


@router.post("/mobile/logout")
async def mobile_logout(body: MobileLogoutBody):
    if body.refresh_token:
        db = get_db()
        await _revoke_refresh(db, body.refresh_token)
    return {"ok": True}


@router.post("/logout")
async def logout(request: Request, response: Response):
    db = get_db()
    token = request.cookies.get("refresh_token")
    if token:
        await _revoke_refresh(db, token)
    clear_auth_cookies(response)
    return {"ok": True}


@router.get("/me")
async def me(request: Request, response: Response, user: dict | None = Depends(get_optional_user)):
    """Return a quiet guest response while preserving refreshable sessions.

    Public pages can bootstrap auth without producing an expected 401 in every
    guest browser. A stale access cookie is refreshed explicitly by the client.
    """
    response.headers["Cache-Control"] = "no-store"
    if user is None and request.cookies.get("refresh_token"):
        response.headers["X-Session-Refresh"] = "required"
    if user is not None:
        user = await with_areas(user)
        # Benutzername selbst gewählt? (#2700) - mit dem offenen Fall (Google-Konto, später mit Passwort) aus der Einwilligung.
        user.update(username_state(user, auto_named=user["id"] in await auto_named_ids(get_db(), [user])))
        # XP (#617): ein Tag mit Anmeldung - einmal je Tag, der Rest ist ein Blick in den Speicher.
        try:
            from services import xp
            await xp.daily_login_once(user["id"])
        except Exception:
            logger.warning("[xp] Tagesbonus für die Anmeldung von %s nicht vergeben", log_safe(user.get("id")), exc_info=True)
        # Löwen-Rahmen in Kopf und Seitenleiste (#2753): Level und Prestige - nur ein Blick in user_xp.
        user["achievement_level"] = await own_frame_level(get_db(), user["id"])
        # App-Nutzer: die LionsAPP fragt hier beim Start und beim Zurückkehren - ein Tag mit der App (einmal je Tag).
        # Gezählt wird nur eine Anfrage, die über eine Sitzung der App angemeldet ist - nicht an Kopfzeilen.
        from services import achievement_triggers
        if await achievement_triggers.is_app_session(request, user["id"]):
            await achievement_triggers.note_app_day(user["id"])
    return user


@router.post("/refresh")
async def refresh(request: Request, response: Response):
    token = request.cookies.get("refresh_token")
    if not token:
        raise HTTPException(status_code=401, detail="No refresh token")
    db = get_db()
    _user, access, refresh_token = await _rotate_session(db, token, request)
    set_auth_cookies(response, access, refresh_token, remember=token_remembers(_decode(refresh_token)))
    return {"ok": True}


async def _current_session_family(db, request: Request) -> str | None:
    token = request.cookies.get("access_token")
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
    if not token:
        return None
    try:
        payload = _decode(token)
    except HTTPException:
        return None
    family = payload.get("fam")
    if family:
        return family
    sid = payload.get("sid")
    if not sid:
        return None
    doc = await db.refresh_tokens.find_one({"jti": sid}, {"_id": 0, "family_id": 1})
    return (doc or {}).get("family_id") or sid


@router.get("/sessions")
async def list_sessions(request: Request, user: dict = Depends(get_current_user)):
    """Active sessions/devices of the current user."""
    db = get_db()
    current_family = await _current_session_family(db, request)
    now = datetime.now(timezone.utc)
    rows = await db.auth_sessions.find(
        {"user_id": user["id"], "revoked": {"$ne": True}}, {"_id": 0}
    ).sort("last_active", -1).to_list(100)
    sessions = []
    for row in rows:
        expires_at = as_utc_datetime(row.get("expires_at"))
        if expires_at and expires_at <= now:
            continue
        created_at = as_utc_datetime(row.get("created_at"))
        last_active = as_utc_datetime(row.get("last_active"))
        sessions.append({
            "id": row.get("id"),
            "created_at": created_at.isoformat() if created_at else None,
            "last_active": last_active.isoformat() if last_active else None,
            "user_agent": row.get("user_agent") or "",
            "ip": row.get("ip") or "",
            "client": row.get("client") or "web",
            # Gerät der App (#942): „Pixel 9 · Android 16“ statt nur „Mobile“; die Website hat keins.
            "device": row.get("device_name") or "",
            "current": bool(current_family and row.get("family_id") == current_family),
            # „Bleibt angemeldet bis …“ (#348); verlängert sich mit jeder Nutzung.
            "expires_at": expires_at.isoformat() if expires_at else None,
        })
    return sessions


@router.delete("/sessions/{session_id}")
async def revoke_session(session_id: str, request: Request, user: dict = Depends(get_current_user)):
    """Log out a single device/session of the current user."""
    db = get_db()
    row = await db.auth_sessions.find_one({"id": session_id, "user_id": user["id"]}, {"_id": 0})
    if not row:
        raise HTTPException(status_code=404, detail="Sitzung nicht gefunden")
    await _revoke_refresh_family(db, user["id"], row["family_id"], "user_revoked")
    current_family = await _current_session_family(db, request)
    return {"ok": True, "current": bool(current_family and row["family_id"] == current_family)}


@router.post("/sessions/logout-all")
async def logout_all_sessions(request: Request, user: dict = Depends(get_current_user)):
    """Log out every other device; the current session stays alive."""
    db = get_db()
    current_family = await _current_session_family(db, request)
    if not current_family:
        raise HTTPException(status_code=400, detail="Aktuelle Sitzung konnte nicht bestimmt werden. Bitte neu anmelden.")
    rows = await db.auth_sessions.find(
        {"user_id": user["id"], "revoked": {"$ne": True}}, {"_id": 0, "family_id": 1}
    ).to_list(500)
    revoked = 0
    for row in rows:
        family_id = row.get("family_id")
        if not family_id or family_id == current_family:
            continue
        await _revoke_refresh_family(db, user["id"], family_id, "user_revoked")
        revoked += 1
    # Browser-Anmeldungen anderer Sitzungen (#1163), auch solche ohne Sitzungs-Eintrag.
    from services.web_push import forget_other_sessions

    await forget_other_sessions(db, user["id"], current_family)
    # Sweep legacy refresh tokens that never got a session document.
    await db.refresh_tokens.update_many(
        {"user_id": user["id"], "revoked": {"$ne": True}, "family_id": {"$ne": current_family}},
        {"$set": {"revoked": True, "revoked_at": now_utc(), "revocation_reason": "user_revoked"}},
    )
    return {"ok": True, "revoked_sessions": revoked}


@router.post("/forgot-password")
async def forgot_password(body: ForgotPasswordBody, request: Request):
    db = get_db()
    email = body.email.lower().strip()
    # Limits je IP und E-Mail (Hash statt Adresse), Honeypot und Token (#2067).
    spam = await _recovery_is_spam(request, body, "forgot_password", email)
    user = None if spam else await db.users.find_one({"email": email})
    # Always return ok to prevent user enumeration
    if user:
        token = secrets.token_urlsafe(32)
        # Nur der neueste Link gilt (#1031). Eine offene Einladung des Vorstands bleibt davon unberührt.
        await db.password_reset_tokens.update_many(
            {"user_id": user["id"], "used": False, "purpose": {"$ne": "admin_invite"}},
            {"$set": {"used": True, "used_at": now_utc(), "invalidated_reason": "superseded"}},
        )
        await db.password_reset_tokens.insert_one({
            "id": new_id(),
            "token_hash": hash_token(token),
            "user_id": user["id"],
            "used": False,
            "created_at": now_utc().isoformat(),
            "expires_at": datetime.now(timezone.utc) + timedelta(hours=1),
        })
        # SMTP / Resend integration — try to send actual email
        frontend = os.environ.get("FRONTEND_URL", "").rstrip("/")
        reset_url = f"{frontend}/reset-password?token={token}" if frontend else f"/reset-password?token={token}"
        await send_template("password_reset", email, reset_url=reset_url)
    return {"ok": True, "message": "Falls diese E-Mail registriert ist, wurde ein Link gesendet."}


@router.post("/resend-verification")
async def resend_verification(body: ForgotPasswordBody, request: Request):
    db = get_db()
    email = body.email.lower().strip()
    spam = await _recovery_is_spam(request, body, "resend_verification", email)
    user = None if spam else await db.users.find_one({"email": email})
    if user and user.get("email_verified") is False and user.get("is_active") is not False and not user.get("is_banned"):
        await _send_email_verification(db, user)
    return {"ok": True, "message": "Falls eine Bestätigung aussteht, wurde der Versand angefordert. Bitte prüfe in einigen Minuten dein Postfach und den Spam-Ordner."}


@router.post("/verify-email")
async def verify_email(body: EmailVerificationBody, request: Request):
    await enforce_rate_limit(request, "auth:verify:ip", limit=30, window_seconds=3600)
    token = body.token.strip()
    if not token:
        raise HTTPException(status_code=400, detail="Bestätigungs-Token fehlt")
    db = get_db()
    doc = await db.email_verification_tokens.find_one({"token_hash": hash_token(token), "used": False})
    if not doc:
        raise HTTPException(status_code=400, detail="Bestätigungslink ist ungültig oder wurde bereits verwendet.")
    expires_at = as_utc_datetime(doc.get("expires_at"))
    if not expires_at or expires_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Bestätigungslink ist abgelaufen.")
    user = await db.users.find_one({"id": doc["user_id"]})
    if not user:
        raise HTTPException(status_code=400, detail="Konto wurde nicht gefunden.")
    now = now_utc()
    await db.email_verification_tokens.update_many(
        {"user_id": user["id"], "used": False},
        {"$set": {"used": True, "used_at": now}},
    )
    await db.users.update_one(
        {"id": user["id"]},
        {"$set": {"email_verified": True, "email_verified_at": now, "updated_at": now.isoformat()}, "$unset": {"signup_next": ""}},
    )
    await send_template("registration", user["email"], display_name=user.get("display_name") or user.get("username"))
    # Das Ziel vom Registrieren (#1225) - die Seite schickt nach dem Einloggen dorthin.
    return {"ok": True, "next": safe_next_path(user.get("signup_next"))}


@router.post("/mfa/complete")
async def complete_mfa_login(body: MfaLoginBody, request: Request, response: Response):
    await enforce_rate_limit(request, "auth:mfa:ip", limit=20, window_seconds=900)
    db = get_db()
    now = now_utc()
    challenge = await db.mfa_login_challenges.find_one(
        {
            "ticket_hash": hash_token(body.ticket.strip()),
            "used": False,
            "expires_at": {"$gt": now},
            "attempts": {"$lt": MFA_ATTEMPTS_PER_LOGIN},
        },
    )
    if not challenge:
        raise HTTPException(status_code=401, detail="MFA-Anmeldung ist ungültig oder abgelaufen.", headers=MFA_CHALLENGE_INVALID)
    user_agent, ip = _request_identity(request)
    if challenge.get("ip") != ip or challenge.get("user_agent") != user_agent:
        raise HTTPException(status_code=401, detail="MFA-Anmeldung gehört zu einem anderen Gerät.", headers=MFA_CHALLENGE_INVALID)
    user = _eligible_session_user(await db.users.find_one({"id": challenge["user_id"]}))
    # Je Konto begrenzt (#1032), sonst brächte jede neue Anmeldung wieder fünf frische Versuche. Der Platz wird vor
    # der Prüfung atomar reserviert und nach einem richtigen Code zurückgegeben - es zählen nur Fehlversuche. Eine
    # Anmeldung, die hier ankommt, hat das Passwort schon bestanden. Das Konto steht im Zähler nur als Schlüssel-Hash.
    account_slot = await enforce_rate_limit(
        request, "auth:mfa:user", limit=MFA_ATTEMPTS_PER_ACCOUNT, window_seconds=900, subject=keyed_subject(user["id"]),
    )
    # Den Versuch zählen, bevor der Code geprüft wird - so bleiben es fünf, auch wenn viele gleichzeitig ankommen.
    attempt = await db.mfa_login_challenges.find_one_and_update(
        {
            "_id": challenge["_id"],
            "used": False,
            "expires_at": {"$gt": now},
            "attempts": {"$lt": MFA_ATTEMPTS_PER_LOGIN},
        },
        {"$inc": {"attempts": 1}},
    )
    if not attempt:
        await release_rate_limit(account_slot)
        raise HTTPException(status_code=401, detail="MFA-Anmeldung ist ungültig oder abgelaufen.", headers=MFA_CHALLENGE_INVALID)
    if not await _verify_mfa_code(db, user, body.code):
        await db.mfa_login_challenges.update_one({"_id": challenge["_id"]}, {"$set": {"last_failed_at": now}})
        await _security_audit(db, user["id"], "auth.mfa.failed", request)
        raise HTTPException(status_code=401, detail="Ungültiger MFA- oder Wiederherstellungscode.")
    await release_rate_limit(account_slot)
    claimed = await db.mfa_login_challenges.find_one_and_update(
        {"_id": challenge["_id"], "used": False},
        {"$set": {"used": True, "used_at": now}},
        return_document=ReturnDocument.BEFORE,
    )
    if not claimed:
        raise HTTPException(status_code=401, detail="MFA-Anmeldung wurde bereits verwendet.", headers=MFA_CHALLENGE_INVALID)
    client = "mobile" if challenge.get("client") == "mobile" or body.client == "mobile" else "web"
    await _security_audit(db, user["id"], "auth.mfa.login", request)
    if client == "mobile":
        access, refresh = await _issue_mobile_session(db, user, request, mfa_verified=True, remember=challenge.get("remember") is not False)
        public = _public_user(user)
        await _attach_membership(public)
        return {"user": public, "access_token": access, "refresh_token": refresh, "token_type": "bearer",
                "passkey_ticket": await _passkey_enroll_ticket(db, user["id"])}
    await _issue_session(db, response, user, request, mfa_verified=True, remember=challenge.get("remember") is not False)
    public = _public_user(user)
    await _attach_membership(public)
    return public


@router.post("/mfa/cancel")
async def cancel_mfa_login(body: MfaCancelBody, request: Request):
    """MFA-Abfrage abbrechen (#996): danach gilt sie am Server nicht mehr, auch nicht in den restlichen Minuten.

    Wer das Ticket hat, darf es verwerfen - mehr nicht. Die Antwort ist immer dieselbe und sagt nicht, ob es die
    Abfrage gab; ein zweiter Abbruch ändert nichts.
    """
    await enforce_rate_limit(request, "auth:mfa-cancel:ip", limit=30, window_seconds=900)
    ticket = body.ticket.strip()
    if ticket:
        await get_db().mfa_login_challenges.update_one(
            {"ticket_hash": hash_token(ticket), "used": False},
            {"$set": {"used": True, "used_at": now_utc(), "invalidated_reason": "cancelled"}},
        )
    return {"ok": True}


@router.post("/consent")
async def accept_current_consent(body: ConsentBody, user: dict = Depends(get_current_user)):
    if not (body.accept_privacy and body.accept_terms):
        raise HTTPException(400, "Datenschutz und Nutzungsbedingungen müssen akzeptiert werden.")
    db = get_db()
    privacy_version = os.environ.get("PRIVACY_POLICY_VERSION", "2026-08-26")
    terms_version = os.environ.get("TERMS_VERSION", "2026-08-26")
    now = now_utc()
    await db.users.update_one({"id": user["id"]}, {"$set": {
        "accepted_privacy": True, "accepted_terms": True,
        "privacy_policy_version": privacy_version, "terms_version": terms_version,
        "consent_required": False, "consent_updated_at": now.isoformat(), "updated_at": now.isoformat(),
    }})
    await _record_registration_consents(
        db, user["id"], privacy=True, terms=True,
        newsletter=bool(user.get("newsletter_consent")), source="policy_reconsent",
    )
    return {"ok": True, "privacy_policy_version": privacy_version, "terms_version": terms_version}


@router.get("/mfa/status")
async def mfa_status(user: dict = Depends(get_current_user)):
    db = get_db()
    secret_state = await db.users.find_one(
        {"id": user["id"]},
        {"_id": 0, "mfa_recovery_code_hashes": 1},
    ) or {}
    from services.admin_mfa_policy import refresh as admin_mfa_enforced
    from services.permissions import MFA_AREAS, areas_for

    has_admin_area = bool(MFA_AREAS & await areas_for(user))
    enforced = await admin_mfa_enforced(db)
    return {
        # Zwei-Faktor gilt für jeden Adminbereich außer Moderation - egal, ob er aus der Rolle, einer Freigabe, einem
        # Vorstandsposten oder einer Dolibarr-Funktion kommt. Pflicht nur, solange der Schalter an ist (#2954), sonst
        # empfohlen.
        "required_for_admin": has_admin_area and enforced,
        "recommended_for_admin": has_admin_area and not enforced,
        "enabled": bool(user.get("mfa_enabled")),
        "session_verified": bool(user.get("auth_mfa_verified")),
        "recovery_codes_remaining": len(secret_state.get("mfa_recovery_code_hashes") or []),
    }


@router.post("/mfa/setup")
async def setup_mfa(body: MfaPasswordBody, request: Request, user: dict = Depends(get_current_user)):
    # Freiwillig für alle (#348). Pflicht bleibt es nur für Adminbereiche - und wer einen
    # Bereich per Freigabe oder Funktion hat, muss es überhaupt einrichten können.
    await enforce_rate_limit(request, "auth:mfa-setup:user", limit=5, window_seconds=3600, subject=user["id"])
    db = get_db()
    full = await db.users.find_one({"id": user["id"]})
    if not full or not full.get("password_login_available", full.get("auth_provider") != "google"):
        raise HTTPException(status_code=400, detail="Bitte zuerst ein eigenes Passwort über Passwort vergessen setzen.")
    if not await verify_user_password_async(full, body.current_password):
        raise HTTPException(status_code=400, detail="Aktuelles Passwort falsch")
    secret = generate_totp_secret()
    now = now_utc()
    await db.users.update_one({"id": user["id"]}, {"$set": {
        "mfa_pending_secret": encrypt_secret(secret),
        "mfa_pending_created_at": now,
        "updated_at": now.isoformat(),
    }})
    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0, "club_name": 1}) or {}
    issuer = branding.get("club_name") or CLUB_NAME
    return {"secret": secret, "provisioning_uri": provisioning_uri(secret, user["email"], issuer)}


@router.post("/mfa/enable")
async def enable_mfa(body: MfaCodeBody, request: Request, user: dict = Depends(get_current_user)):
    db = get_db()
    full = await db.users.find_one({"id": user["id"]})
    pending_at = as_utc_datetime((full or {}).get("mfa_pending_created_at"))
    secret = decrypt_secret((full or {}).get("mfa_pending_secret"))
    if not secret or not pending_at or pending_at < datetime.now(timezone.utc) - timedelta(minutes=10):
        raise HTTPException(status_code=400, detail="MFA-Einrichtung ist abgelaufen. Bitte neu starten.")
    counter = matching_totp_counter(secret, body.code)
    if counter is None:
        raise HTTPException(status_code=400, detail="Der Bestätigungscode ist ungültig.")
    recovery_codes = generate_recovery_codes()
    now = now_utc()
    # Nur die Anfrage, die genau diese Einrichtung abschließt, schaltet ein (#1032): bei zwei gleichzeitigen bekäme
    # sonst die Person Codes angezeigt, die die zweite schon wieder überschrieben hat.
    result = await db.users.update_one({
        "id": user["id"],
        "mfa_pending_secret": full["mfa_pending_secret"],
        "mfa_enabled": {"$ne": True},
    }, {
        "$set": {
            "mfa_enabled": True,
            "mfa_secret": encrypt_secret(secret),
            "mfa_recovery_code_hashes": [hash_token(code) for code in recovery_codes],
            # Der Code der Einrichtung ist damit verbraucht und meldet nicht auch noch an (#1032).
            "mfa_totp_last_counter": counter,
            "mfa_enabled_at": now,
            "updated_at": now.isoformat(),
        },
        "$unset": {"mfa_pending_secret": "", "mfa_pending_created_at": ""},
    })
    if result.modified_count != 1:
        raise HTTPException(status_code=400, detail="MFA-Einrichtung ist abgelaufen. Bitte neu starten.")
    await _security_audit(db, user["id"], "auth.mfa.enabled", request)
    return {"ok": True, "recovery_codes": recovery_codes, "requires_new_login": True}


@router.post("/mfa/disable")
async def disable_mfa(body: MfaDisableBody, request: Request, user: dict = Depends(get_current_user)):
    await enforce_rate_limit(request, "auth:mfa-disable:user", limit=5, window_seconds=900, subject=user["id"])
    db = get_db()
    full = await db.users.find_one({"id": user["id"]})
    if not full or not full.get("mfa_enabled"):
        raise HTTPException(status_code=400, detail="MFA ist nicht aktiviert.")
    if not await verify_user_password_async(full, body.current_password):
        raise HTTPException(status_code=400, detail="Aktuelles Passwort falsch")
    if not await _verify_mfa_code(db, full, body.code):
        raise HTTPException(status_code=400, detail="MFA- oder Wiederherstellungscode ist ungültig.")
    now = now_utc()
    await db.users.update_one({"id": user["id"]}, {
        "$set": {"mfa_enabled": False, "updated_at": now.isoformat()},
        "$unset": {"mfa_secret": "", "mfa_recovery_code_hashes": "", "mfa_totp_last_counter": "", "mfa_enabled_at": ""},
    })
    await _revoke_all_auth_sessions(db, user["id"], "mfa_disabled")
    await _security_audit(db, user["id"], "auth.mfa.disabled", request)
    return {"ok": True, "requires_new_login": True}


@router.post("/reset-password")
async def reset_password(body: ResetPasswordBody, request: Request):
    await enforce_rate_limit(request, "auth:reset:ip", limit=20, window_seconds=900)
    db = get_db()
    doc = await db.password_reset_tokens.find_one({"token_hash": hash_token(body.token), "used": False})
    if not doc:
        raise HTTPException(status_code=400, detail="Ungültiger oder abgelaufener Token")
    # Expiry check (defense-in-depth; Mongo TTL also handles it)
    exp = as_utc_datetime(doc.get("expires_at"))
    if exp and exp < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Token abgelaufen")
    is_invite = doc.get("purpose") == "admin_invite"
    if is_invite and not (body.accept_privacy and body.accept_terms):
        raise HTTPException(status_code=400, detail="Datenschutz und Nutzungsbedingungen müssen für die Kontoaktivierung akzeptiert werden.")
    now = now_utc()
    # Genau einmal (#1031): den Link zuerst atomar für diese Anfrage reservieren. Kommt derselbe Link zweimal
    # gleichzeitig an, gewinnt nur eine Anfrage. Verbraucht ist er erst, wenn das Passwort wirklich gesetzt ist;
    # scheitert das, wird die Reservierung zurückgenommen. Bricht der Prozess dazwischen ab, läuft sie von selbst ab.
    claim_id = new_id()
    claimed = await db.password_reset_tokens.find_one_and_update(
        {
            "id": doc["id"],
            "used": False,
            "expires_at": {"$gt": now},
            "$or": [{"claimed_until": {"$exists": False}}, {"claimed_until": {"$lt": now}}],
        },
        {"$set": {"claim_id": claim_id, "claimed_until": now + timedelta(minutes=RESET_CLAIM_MINUTES)}},
    )
    if not claimed:
        raise HTTPException(status_code=400, detail="Ungültiger oder abgelaufener Token")
    try:
        await _set_password_from_link(db, doc, body, now)
    except BaseException:
        await db.password_reset_tokens.update_one(
            {"id": doc["id"], "claim_id": claim_id}, {"$unset": {"claim_id": "", "claimed_until": ""}},
        )
        raise
    await db.password_reset_tokens.update_one(
        {"id": doc["id"], "claim_id": claim_id},
        {"$set": {"used": True, "used_at": now}, "$unset": {"claimed_until": ""}},
    )
    if is_invite:
        await _record_registration_consents(
            db, doc["user_id"], privacy=True, terms=True, newsletter=False, source="admin_invitation",
        )
    # Das Passwort ist neu gesetzt: weitere offene Links desselben Kontos (auch eine Einladung) gelten nicht mehr.
    await db.password_reset_tokens.update_many(
        {"user_id": doc["user_id"], "used": False},
        {"$set": {"used": True, "used_at": now, "invalidated_reason": "password_set"}},
    )
    await db.refresh_tokens.update_many(
        {"user_id": doc["user_id"], "revoked": {"$ne": True}},
        {"$set": {
            "revoked": True,
            "revoked_at": now_utc(),
            "revocation_reason": "password_reset",
        }},
    )
    await _revoke_all_auth_sessions(db, doc["user_id"], "password_reset")
    return {"ok": True}


async def _set_password_from_link(db, doc: dict, body: ResetPasswordBody, now: datetime) -> None:
    """Das neue Passwort (bei einer Einladung samt Zustimmung) setzen - schlägt fehl, wenn das Konto fehlt."""
    is_invite = doc.get("purpose") == "admin_invite"
    updates = {
        **password_fields(body.new_password),
        "password_setup_required": False,
        "password_login_available": True,
        "auth_provider": "hybrid",
        "email_verified": True,
        "updated_at": now.isoformat(),
    }
    if is_invite:
        updates.update({
            "accepted_privacy": True, "accepted_terms": True, "consent_required": False,
            "privacy_policy_version": os.environ.get("PRIVACY_POLICY_VERSION", "2026-08-26"),
            "terms_version": os.environ.get("TERMS_VERSION", "2026-08-26"),
        })
    result = await db.users.update_one(
        {"id": doc["user_id"]},
        {"$set": updates},
    )
    if result.matched_count != 1:
        raise HTTPException(status_code=400, detail="Ungültiger oder abgelaufener Token")


@router.post("/change-password")
async def change_password(body: ChangePasswordBody, request: Request, user: dict = Depends(get_current_user)):
    # Begrenzt wie die übrigen Konto-Endpunkte, die das Passwort prüfen (#1510).
    await enforce_rate_limit(request, "auth:change-password:user", limit=8, window_seconds=900, subject=user["id"])
    db = get_db()
    full = await db.users.find_one({"id": user["id"]})
    if not full or not await verify_user_password_async(full, body.current_password):
        raise HTTPException(status_code=400, detail="Aktuelles Passwort falsch")
    await db.users.update_one(
        {"id": user["id"]},
        {"$set": {**await run_password_work(password_fields, body.new_password),
                  "updated_at": now_utc().isoformat()}},
    )
    await db.refresh_tokens.update_many(
        {"user_id": user["id"], "revoked": {"$ne": True}},
        {"$set": {
            "revoked": True,
            "revoked_at": now_utc(),
            "revocation_reason": "password_change",
        }},
    )
    await _revoke_all_auth_sessions(db, user["id"], "password_change")
    return {"ok": True}
