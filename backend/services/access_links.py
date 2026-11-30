"""Special access links for invite-only or restricted content."""
import hashlib
import secrets
from datetime import datetime, timezone
from urllib.parse import urlencode

from models import now_utc

TARGET_TYPES = {"event", "tournament", "fastlap"}
# „display“ (#1110): nur den Turnierbaum-TV eines Turniers ansehen - kein Turnier, keine Anmeldung, kein Ergebnis.
# Angelegt und widerrufen wird so ein Link nur unter TV & Beamer, nie über die allgemeinen Speziallinks.
# „tally“ (#2616): das Terminal der Getränke-Strichliste eines Events - Namen und Getränke lesen, Striche setzen, sonst
# nichts. Angelegt und widerrufen nur beim Event unter „Getränke-Strichliste“.
ACCESS_GRANTS = {"view", "register", "submit", "display", "tally"}
# Diese Zugänge wohnen bei ihrer eigenen Verwaltung und stehen nicht in der Liste der Speziallinks.
OWN_PLACE_GRANTS = ("display", "tally")
# Begleitpersonen (#2615): der persönliche Link einer Begleitung ist ein Zugangslink mit diesem Zweck - nur ``view``, nur
# dieses Event, und nur, solange die Anmeldung läuft und die Begleitung mit genau diesem Link darin steht.
COMPANION_PURPOSE = "companion"
COMPANION_LIVE_STATUSES = ("registered", "checked_in", "waitlist")


def is_companion_link(link: dict | None) -> bool:
    return bool(link and link.get("purpose") == COMPANION_PURPOSE)


async def _companion_link_live(db, link: dict) -> bool:
    """Die Anmeldung läuft noch und führt die Begleitung mit genau diesem Link (ein neuer Link, Entfernen, Abmelden oder
    die Absage des Events beenden ihn so ohne eigenen Schritt)."""
    return bool(await db.event_registrations.find_one(
        {"id": link.get("registration_id"), "event_id": link.get("target_id"), "status": {"$in": list(COMPANION_LIVE_STATUSES)},
         "companions": {"$elemMatch": {"id": link.get("companion_id"), "link_id": link.get("id")}}},
        {"_id": 1},
    ))


async def _companion_link_of(db, user: dict | None, target_type: str, target_id: str) -> dict | None:
    """Eine Begleitung mit verknüpftem Konto braucht den Link nicht mehr: ihr Konto öffnet dieses eine Event."""
    if target_type != "event" or not user or not user.get("id"):
        return None
    # Alle Treffer, nicht irgendeinen (Review 2): ein toter Link aus einer früheren Anmeldung verdeckt sonst den lebenden.
    async for link in db.access_links.find(
        {"purpose": COMPANION_PURPOSE, "user_id": user["id"], "target_type": "event", "target_id": target_id,
         "is_active": {"$ne": False}},
        {"_id": 0},
    ):
        expires_at = parse_dt(link.get("expires_at"))
        if expires_at and now_utc() > expires_at:
            continue
        if await _companion_link_live(db, link):
            return link
    return None


def new_access_token() -> str:
    return secrets.token_urlsafe(32)


def hash_access_token(token: str) -> str:
    return hashlib.sha256(str(token or "").encode("utf-8")).hexdigest()


def parse_dt(value) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def public_access_link_payload(link: dict | None) -> dict | None:
    if not link:
        return None
    return {
        "id": link.get("id"),
        "target_type": link.get("target_type"),
        "target_id": link.get("target_id"),
        "grants": link.get("grants") or [],
        "expires_at": link.get("expires_at"),
        "max_uses": link.get("max_uses"),
        "use_count": int(link.get("use_count") or 0),
    }


def access_path(target_type: str, target: dict, token: str) -> str:
    slug = target.get("slug") or target.get("id") or target.get("target_id")
    path = {
        "event": f"/events/{slug}",
        "tournament": f"/tournaments/{slug}",
        "fastlap": f"/fastlap/{slug}",
    }.get(target_type)
    if not path:
        raise ValueError("Unsupported access link target type")
    return f"{path}?{urlencode({'access': token})}"


async def validate_access_link(
    db,
    token: str | None,
    target_type: str,
    target_id: str,
    user: dict | None = None,
    grant: str = "view",
) -> dict | None:
    raw = str(token or "").strip()
    if target_type not in TARGET_TYPES or grant not in ACCESS_GRANTS:
        return None
    if not raw:
        return await _companion_link_of(db, user, target_type, target_id) if grant == "view" else None
    link = await db.access_links.find_one(
        {
            "token_hash": hash_access_token(raw),
            "target_type": target_type,
            "target_id": target_id,
            "is_active": {"$ne": False},
        },
        {"_id": 0},
    )
    if not link:
        return None
    grants = set(link.get("grants") or [])
    if grant not in grants and "*" not in grants:
        return None
    expires_at = parse_dt(link.get("expires_at"))
    if expires_at and now_utc() > expires_at:
        return None
    max_uses = link.get("max_uses")
    if max_uses is not None and int(link.get("use_count") or 0) >= int(max_uses):
        return None
    user_id = link.get("user_id")
    if user_id and (not user or user.get("id") != user_id):
        return None
    email = (link.get("email") or "").strip().lower()
    if email and (not user or str(user.get("email") or "").strip().lower() != email):
        return None
    if is_companion_link(link) and (grant != "view" or not await _companion_link_live(db, link)):
        return None
    return link


class AccessLinkUsedUp(Exception):
    """Der Link trägt keine weitere Anmeldung mehr: aufgebraucht oder inzwischen widerrufen."""

    detail = "Dieser Zugangslink ist aufgebraucht oder nicht mehr gültig."


async def claim_access_link_use(db, link: dict | None, user: dict | None = None) -> bool:
    """Eine Nutzung des Links belegen, bevor die Anmeldung geschrieben wird (#1036).

    Prüfen und Hochzählen sind ein einziger bedingter Schreibzugriff: Nur ein aktiver Link mit freier Nutzung wird
    hochgezählt - zwei gleichzeitige Anmeldungen können ein Limit nicht gemeinsam überschreiten. Dieselbe Person zählt
    nur einmal (``used_by``), auch nach Abmelden und erneutem Anmelden. ``True``: neu gezählt (bei einem Fehler danach
    mit ``release_access_link_use`` zurückgeben), ``False``: diese Person war schon gezählt. Kein Platz mehr oder
    widerrufen: ``AccessLinkUsedUp``.
    """
    if not link or not link.get("id"):
        return False
    now = now_utc()
    expires_at = parse_dt(link.get("expires_at"))
    if expires_at and now >= expires_at:
        raise AccessLinkUsedUp()
    user_id = (user or {}).get("id")
    # Abgelaufen zählt wie widerrufen - auch wenn der Link zwischen Prüfung und Anmeldung abläuft. Gespeichert wird
    # der Ablauf in UTC (``access_link_routes``), so lässt er sich im Filter direkt vergleichen.
    query = {"id": link["id"], "is_active": {"$ne": False},
             "$or": [{"expires_at": None}, {"expires_at": {"$gt": now.isoformat()}}]}
    max_uses = link.get("max_uses")
    if max_uses is not None:
        query["max_uses"] = max_uses
        query["use_count"] = {"$lt": int(max_uses)}
    if user_id:
        query["used_by"] = {"$ne": user_id}
    update = {"$inc": {"use_count": 1}, "$set": {"last_used_at": now.isoformat(), "last_used_by": user_id}}
    if user_id:
        update["$addToSet"] = {"used_by": user_id}
    if (await db.access_links.update_one(query, update)).modified_count:
        return True
    counted = {"id": link["id"], "is_active": {"$ne": False}, "used_by": user_id}
    if user_id and await db.access_links.find_one(counted, {"_id": 1}):
        return False
    raise AccessLinkUsedUp()


async def release_access_link_use(db, link: dict | None, user: dict | None = None) -> None:
    """Eine belegte Nutzung zurückgeben, wenn die Anmeldung danach doch nicht zustande kam."""
    if not link or not link.get("id"):
        return
    user_id = (user or {}).get("id")
    query = {"id": link["id"], "use_count": {"$gt": 0}}
    update = {"$inc": {"use_count": -1}}
    if user_id:
        query["used_by"] = user_id
        update["$pull"] = {"used_by": user_id}
    await db.access_links.update_one(query, update)


async def touch_access_link(db, link: dict | None, user: dict | None = None, min_interval_seconds: int = 300) -> None:
    """Record that a link was seen without consuming action uses."""
    if not link or not link.get("id"):
        return
    last_used_at = parse_dt(link.get("last_used_at"))
    current = now_utc()
    if last_used_at and (current - last_used_at).total_seconds() < min_interval_seconds:
        return
    await db.access_links.update_one(
        {"id": link["id"]},
        {
            "$set": {
                "last_used_at": current.isoformat(),
                "last_used_by": (user or {}).get("id"),
                "updated_at": current.isoformat(),
            },
        },
    )
