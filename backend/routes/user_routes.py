"""User profile + admin user management routes."""
from services.brand_colors import brand_or_default
from services import game_plaque
import logging
import os
import secrets
import re
from datetime import datetime, timezone, timedelta
from urllib.parse import urlparse
from fastapi import APIRouter, HTTPException, Depends, Header, Query, Request
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError
from database import get_db
from auth import get_current_user, get_optional_user, require_super, hash_token, require_area
from email_service import send_template
from services.competition_privacy import registration_match_snapshot
from services.competition_standings import registration_match_summary
from services.league_scope import is_league_staffel, league_label
from services.membership_service import get_membership, derived_user_type, is_active_member
from services import xp
from services.levels import level_view
from services.profile_references import personal_profile_references
from services.achievement_visibility import sees_hidden_achievements
from services.notification_preferences import (
    DELIVERY_CHANNEL_PREFERENCES,
    OPTIONAL_EMAIL_PREFERENCES,
    new_account_preferences,
    preference_key,
    public_preferences_payload,
)
from services.query_filters import safe_regex
from services.usernames import (USERNAME_RESERVED, can_be_a_username, username_fields, username_owner_id, username_reserved_for_admin,
                                username_taken)
from services.private_fields import private_projection, strip_private
# Die leerbaren Profilfelder (#2118): ein Blatt-Modul - auch die Kontolöschung leitet ihre Liste daraus ab.
from services.profile_fields import USER_NULLABLE_FIELDS
from models import (
    REGISTRATION_LIMIT,
    AreasUpdate,
    AdminProfileReset, AdminUserCreate, DISPLAY_NAME_MAX, PREFERRED_ROLE_MAX, UserUpdate, RoleUpdate,
    now_utc, new_id,
)

router = APIRouter(prefix="/api/users", tags=["users"])
logger = logging.getLogger(__name__)

# Längengrenzen der Profiltexte (#2126), gleich in pages/user/profile/form.js.
PROFILE_TEXT_LIMITS = {"display_name": ("Anzeigename", DISPLAY_NAME_MAX), "bio": ("Bio", 1000), "preferred_role": ("Bevorzugte Rolle", PREFERRED_ROLE_MAX)}


def _clean(u: dict) -> dict:
    """Private Kontofelder stehen zentral in services/private_fields.py (#1492)."""
    return strip_private(u)


def _check_profile_texts(updates: dict, stored: dict) -> None:
    """Prüft nur, was sich ändert (#2126): alte längere Werte oder ein alter leerer Name lassen sich weiter mitspeichern -
    Web und App schicken beim Speichern auch andere Felder, und ein Konto soll daran nicht hängen bleiben."""
    if "display_name" in updates:
        name = (updates["display_name"] or "").strip()
        if not name and (stored.get("display_name") or "").strip():
            raise HTTPException(422, "Bitte gib einen Anzeigenamen ein – so heißt du überall.")
        if updates["display_name"] != stored.get("display_name"):
            updates["display_name"] = name or stored.get("display_name")
    for field, (label, limit) in PROFILE_TEXT_LIMITS.items():
        value = updates.get(field)
        if not isinstance(value, str) or value == stored.get(field):
            continue
        updates[field] = value.strip()
        if len(updates[field]) > limit:
            raise HTTPException(422, f"{label}: höchstens {limit} Zeichen.")


# Level (#617): eine Kurve für alles in services/levels.py, der Stand je Person in services/xp.py.


def _visibility_aliases(key: str) -> list[str]:
    source_key = {
        "discord": "discord_name",
        "twitch": "twitch_handle",
        "youtube": "youtube_handle",
        "instagram": "instagram_handle",
        "tiktok": "tiktok_handle",
        "x": "x_handle",
        "steam": "steam_id",
        "epic": "epic_id",
        "psn": "psn_id",
        "xbox": "xbox_id",
        "nintendo": "nintendo_fc",
        "ea": "ea_id",
        "riot": "riot_id",
        "battlenet": "battlenet_id",
        "faceit": "faceit_handle",
        "startgg": "startgg_handle",
        "roblox": "roblox_handle",
        "osu": "osu_handle",
        "lichess": "lichess_handle",
        "github": "github_handle",
        "kick": "kick_handle",
        "reddit": "reddit_handle",
        "spotify": "spotify_handle",
        "threads": "threads_handle",
        "facebook": "facebook_handle",
        "linkedin": "linkedin_handle",
        "snapchat": "snapchat_handle",
        "pinterest": "pinterest_handle",
        "telegram": "telegram_handle",
        "wargaming": "wargaming_handle",
        "bungie": "bungie_handle",
        "mastodon": "mastodon_handle",
        "bluesky": "bluesky_handle",
    }.get(key, key)
    aliases = [key, source_key]
    if key == "birth_date":
        aliases += ["birthdate", "birthday"]
    if key == "main_platform":
        aliases.append("main_platforms")   # die Stufe „Plattformen“ gilt auch für das alte Einzelfeld (#2126)
    return list(dict.fromkeys(aliases))


async def _viewer_context(db, viewer: dict | None, target_id: str) -> dict:
    """Wer da schaut - für die Stufen „Community“ (eingeloggt), „Verein“ (Mitglied oder Admin-Team),
    „Nur Admins“ (Admin-Team) und „Privat“ (nur die Person selbst). Einmal je Aufruf berechnet."""
    if not viewer:
        return {"self": False, "logged_in": False, "member": False, "admin": False}
    from services.membership_service import get_membership, is_active_member
    from services.permissions import MFA_AREAS, areas_for, needs_mfa
    areas = await areas_for(viewer)
    # Admin-Team: jeder Bereich (Rolle, Freigabe, Vorstand) - wie in ``require_area`` nur mit bestätigter
    # Zwei-Faktor-Anmeldung (#1469); Moderation geht laut ``MFA_AREAS`` ohne.
    admin = bool(areas - MFA_AREAS) or (bool(areas & MFA_AREAS) and not needs_mfa(viewer))
    member = bool(viewer.get("is_club_member")) or is_active_member(await get_membership(viewer["id"]))
    return {"self": viewer.get("id") == target_id, "logged_in": True, "member": member or admin, "admin": admin}


# Felder, die ohne gewählte Stufe nicht öffentlich sind (#2113, #2126): TikTok und die bevorzugte Rolle ließen sich pflegen,
# erschienen aber nie im Profil und hatten keine Stufe - wer sie eingetragen hat, wurde nie gefragt. Gleich in
# pages/user/profile/visibility.js.
FIELD_DEFAULT_LEVELS = {"tiktok": "private", "preferred_role": "private"}


def _field_visible(user: dict, key: str, profile_public: bool, ctx: dict | None = None) -> bool:
    """Die Stufe eines Felds gegen den Betrachter: public → alle, community → eingeloggt, members →
    Vereinsmitglieder und Admin-Team, admins → Admin-Team, private → nur die Person selbst."""
    if key in (ctx or {}).get("off", ()):
        return False   # vom Verein abgehakt (#558): erscheint nirgends, auch nicht der Person selbst
    if not profile_public:
        return False
    ctx = ctx or {}
    if ctx.get("self"):
        return True
    visibility_map = user.get("profile_visibility") or {}
    visibility = next((visibility_map[a] for a in _visibility_aliases(key) if a in visibility_map), FIELD_DEFAULT_LEVELS.get(key, "public"))
    if visibility == "public":
        return True
    if visibility == "community":
        return bool(ctx.get("logged_in"))
    if visibility == "members":
        return bool(ctx.get("member"))
    if visibility == "admins":
        return bool(ctx.get("admin"))
    return False


def _visible_field(user: dict, key: str, profile_public: bool, ctx: dict | None = None):
    if not _field_visible(user, key, profile_public, ctx):
        return None
    source_key = {
        "discord": "discord_name",
        "twitch": "twitch_handle",
        "youtube": "youtube_handle",
        "instagram": "instagram_handle",
        "tiktok": "tiktok_handle",
        "x": "x_handle",
        "steam": "steam_id",
        "epic": "epic_id",
        "psn": "psn_id",
        "xbox": "xbox_id",
        "nintendo": "nintendo_fc",
        "ea": "ea_id",
        "riot": "riot_id",
        "battlenet": "battlenet_id",
        "faceit": "faceit_handle",
        "startgg": "startgg_handle",
        "roblox": "roblox_handle",
        "osu": "osu_handle",
        "lichess": "lichess_handle",
        "github": "github_handle",
        "kick": "kick_handle",
        "reddit": "reddit_handle",
        "spotify": "spotify_handle",
        "threads": "threads_handle",
        "facebook": "facebook_handle",
        "linkedin": "linkedin_handle",
        "snapchat": "snapchat_handle",
        "pinterest": "pinterest_handle",
        "telegram": "telegram_handle",
        "wargaming": "wargaming_handle",
        "bungie": "bungie_handle",
        "mastodon": "mastodon_handle",
        "bluesky": "bluesky_handle",
    }.get(key, key)
    return user.get(source_key)


def _normalize_twitch_handle(value: str | None) -> str | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    raw = raw.replace("\\", "/")
    if raw.startswith("@"):
        raw = raw[1:]
    parsed = urlparse(raw if raw.startswith(("http://", "https://")) else f"https://{raw}")
    host = (parsed.netloc or "").lower()
    if host in {"twitch.tv", "www.twitch.tv", "m.twitch.tv"}:
        parts = [p for p in parsed.path.split("/") if p]
        raw = parts[0] if parts else ""
    raw = raw.strip().lstrip("@").split("?")[0].split("#")[0]
    raw = re.sub(r"[^A-Za-z0-9_]", "", raw)
    return raw.lower()[:25] or None


def _normalize_social_updates(updates: dict) -> dict:
    if "twitch_handle" in updates:
        updates["twitch_handle"] = _normalize_twitch_handle(updates.get("twitch_handle"))
    return updates


def _normalize_notification_preferences(value) -> dict:
    if not isinstance(value, dict):
        return {}
    allowed = set(OPTIONAL_EMAIL_PREFERENCES) | set(DELIVERY_CHANNEL_PREFERENCES)
    allowed |= {
        preference_key(channel, topic)
        for channel in DELIVERY_CHANNEL_PREFERENCES
        for topic in OPTIONAL_EMAIL_PREFERENCES
    }
    return {key: bool(value[key]) for key in allowed if key in value}


async def _merged_quiet_hours(db, user_id: str, sent: dict | None) -> dict:
    """Ruhezeit (#1206): nur die gesendeten Felder ändern sich, der Rest bleibt wie gespeichert (ohne Speicherstand der
    Vorschlag 22:00 bis 7:00). Geprüft wird das Ganze - auch eine ausgeschaltete Ruhezeit behält gültige Zeiten."""
    from services.quiet_hours_rules import effective, gap_problem

    stored = await db.users.find_one({"id": user_id}, {"_id": 0, "quiet_hours": 1}) or {}
    merged = {**effective(stored), **{key: value for key, value in (sent or {}).items() if value is not None}}
    problem = gap_problem(merged["start"], merged["end"])
    if problem:
        raise HTTPException(status_code=422, detail=problem)
    return {"enabled": bool(merged["enabled"]), "start": merged["start"], "end": merged["end"]}


async def _attach_membership(user: dict) -> dict:
    """Annotate user dict with current membership info."""
    if not user:
        return user
    m = await get_membership(user["id"])
    user["membership"] = m
    user["is_club_member"] = is_active_member(m)
    user["user_type"] = derived_user_type(user, m)
    return user


async def _frontend_base_url() -> str:
    db = get_db()
    frontend = os.environ.get("FRONTEND_URL", "").strip().rstrip("/")
    if frontend:
        return frontend
    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0, "domain": 1}) or {}
    domain = (branding.get("domain") or "").strip().rstrip("/")
    if not domain:
        return ""
    if not domain.startswith(("http://", "https://")):
        domain = "https://" + domain
    return domain


async def _create_invite_token(user_id: str) -> tuple[str, str]:
    db = get_db()
    token = secrets.token_urlsafe(32)
    await db.password_reset_tokens.insert_one({
        "id": new_id(),
        "token_hash": hash_token(token),
        "user_id": user_id,
        "purpose": "admin_invite",
        "used": False,
        "created_at": now_utc().isoformat(),
        "expires_at": datetime.now(timezone.utc) + timedelta(days=7),
    })
    base = await _frontend_base_url()
    return token, f"{base}/reset-password?token={token}&invite=1" if base else f"/reset-password?token={token}&invite=1"


async def _send_user_invite(user: dict, actor: dict) -> dict:
    token, invite_url = await _create_invite_token(user["id"])
    result = await send_template(
        "user_invite",
        user["email"],
        display_name=user.get("display_name") or user.get("username"),
        invite_url=invite_url,
        invited_by=actor.get("display_name") or actor.get("username") or actor.get("email") or "",
        dedupe_key=f"user_invite:{user['id']}:{token[:10]}",
        mail_meta={
            "kind": "user_invite",
            "user_id": user["id"],
            "username": user.get("username"),
            "display_name": user.get("display_name"),
            "invited_by": actor.get("id"),
        },
    )
    return {"invite_url": invite_url, "invite_email": result}


# So viele Konten zeigt die Liste; die Seiten sagen dazu, wenn es mehr sein können (lib/membersList.js).
USERS_LIST_LIMIT = 500


@router.get("")
async def list_users(q: str | None = None, role: str | None = None,
                     user_type: str | None = None,
                     user: dict = Depends(require_area("club"))):
    db = get_db()
    query = {}
    if q:
        pattern = safe_regex(q)
        query["$or"] = [
            {"username": {"$regex": pattern, "$options": "i"}},
            {"email": {"$regex": pattern, "$options": "i"}},
            {"display_name": {"$regex": pattern, "$options": "i"}},
        ]
        # Die Mitgliedsnummer steht an der Mitgliedschaft (#2125).
        numbered = await db.memberships.find({"member_number": {"$regex": pattern, "$options": "i"}}, {"_id": 0, "user_id": 1}).to_list(USERS_LIST_LIMIT)
        if numbered:
            query["$or"].append({"id": {"$in": [row["user_id"] for row in numbered]}})
    if role:
        query["role"] = role
    if user_type:
        query["user_type"] = user_type
    users = await db.users.find(query, private_projection()).to_list(USERS_LIST_LIMIT)
    # Bulk fetch memberships
    user_ids = [u["id"] for u in users]
    members = {
        m["user_id"]: m for m in await db.memberships.find(
            {"user_id": {"$in": user_ids}}, {"_id": 0}
        ).to_list(2000)
    }
    from services.permissions import ban_protected_ids, base_areas
    protected = await ban_protected_ids(users, db)
    # Einladung zum Mitgliedsantrag (#1356/#1357): das Blatt zeigt nur den Stand - eingeladen wird auf „Bewerbungen“.
    from services import membership_invitations
    await membership_invitations._expire_open(db, now_utc().isoformat())
    invitations: dict[str, dict] = {}
    async for row in db.membership_invitations.find(
        {"user_id": {"$in": user_ids}}, {"_id": 0, "user_id": 1, "status": 1, "created_at": 1, "applied_at": 1},
    ).sort("created_at", 1):
        invitations[row["user_id"]] = {key: row.get(key) for key in ("status", "created_at", "applied_at")}
    for u in users:
        m = members.get(u["id"])
        u["membership"] = m
        u["is_club_member"] = is_active_member(m)
        u["user_type"] = derived_user_type(u, m)
        # Konten mit Adminbereich oder Admin-Rolle bannt nur der Superadmin - die Liste sagt es vorher.
        u["ban_protected"] = u["id"] in protected
        # Geschützt ohne Rolle oder Freigabe: der Bereich kommt aus einem Vorstandsposten oder einer Dolibarr-Funktion.
        u["areas_from_board"] = u["id"] in protected and not base_areas(u)
        u["membership_invitation"] = invitations.get(u["id"])
    return users


@router.get("/mention-search")
async def mention_search(
    request: Request,
    q: str | None = None,
    scope: str | None = None,
    scope_id: str | None = None,
    me: dict = Depends(get_current_user),
):
    from services.person_search import SEARCH_LIMIT_WIDE, SEARCH_WINDOW_SECONDS, search_text
    from services.rate_limit import enforce_rate_limit

    db = get_db()
    needle = search_text(q)
    if len(needle) < 1:
        return []
    # Erwähnungen (Runde 5): die höhere Grenze - beim Tippen kommen viele Suchen zusammen.
    await enforce_rate_limit(request, "users:mention_search", SEARCH_LIMIT_WIDE, SEARCH_WINDOW_SECONDS, subject=me["id"])

    query: dict = {"is_active": True, "is_banned": {"$ne": True}}
    scope_key = (scope or "").strip().lower()
    # Turnierleitung (Rolle oder Freigabe, #1350) findet in Teams und Turnieren alle Beteiligten.
    from services.permissions import is_confirmed_tournament_lead

    staff = is_confirmed_tournament_lead(me)

    if scope_key == "team":
        team = await db.teams.find_one({"id": scope_id}, {"_id": 0, "member_ids": 1, "leader_id": 1, "co_leader_ids": 1})
        if not team:
            raise HTTPException(status_code=404, detail="Team nicht gefunden")
        member_ids = team.get("member_ids") or []
        can_see = staff or me["id"] in member_ids or team.get("leader_id") == me["id"] or me["id"] in (team.get("co_leader_ids") or [])
        if not can_see:
            raise HTTPException(status_code=403, detail="Keine Berechtigung")
        query["id"] = {"$in": member_ids}
    elif scope_key == "tournament":
        tournament = await db.tournaments.find_one({"id": scope_id}, {"_id": 0, "id": 1})
        if not tournament:
            raise HTTPException(status_code=404, detail="Turnier nicht gefunden")
        from services.tournament_permissions import leads_tournament

        staff = await leads_tournament(me, scope_id)  # in einer Staffel das Liga-Recht (#2203)
        regs = await db.tournament_registrations.find(
            {"tournament_id": scope_id, "status": {"$in": ["approved", "checked_in"]}},
            {"_id": 0, "user_id": 1, "team_id": 1},
        ).to_list(REGISTRATION_LIMIT)
        reg_user_ids = {row.get("user_id") for row in regs if row.get("user_id")}
        reg_team_ids = {row.get("team_id") for row in regs if row.get("team_id")}
        team_member_ids: set[str] = set()
        if reg_team_ids:
            team_rows = await db.teams.find(
                {"id": {"$in": list(reg_team_ids)}},
                {"_id": 0, "member_ids": 1},
            ).to_list(len(reg_team_ids))
            for team_row in team_rows:
                team_member_ids.update(team_row.get("member_ids") or [])
        staff_rows = await db.tournament_staff_assignments.find(
            {"tournament_id": scope_id, "is_active": {"$ne": False}},
            {"_id": 0, "user_id": 1},
        ).to_list(500)
        tournament_user_ids = reg_user_ids | team_member_ids | {row.get("user_id") for row in staff_rows if row.get("user_id")}
        if not staff and me["id"] not in tournament_user_ids:
            raise HTTPException(status_code=403, detail="Keine Berechtigung")
        query["id"] = {"$in": list(tournament_user_ids)}
        if not staff:
            # Im Turnier (#2700, services/person_search.py): private Profile nur mit dem exakten Benutzernamen und dann
            # nur mit ihm - außer eigene Chats. Im Team sehen sich die Mitglieder ohnehin, global nur öffentliche Profile.
            from services.person_search import contacts_of, findable, search_filter, shown_person

            contacts = await contacts_of(db, me["id"])
            users = await findable(db, await db.users.find(
                {**query, **search_filter(needle, contacts)},
                {"_id": 0, "id": 1, "username": 1, "display_name": 1, "avatar_url": 1, "privacy_public_profile": 1, "anonymized_at": 1,
                 "username_chosen": 1, "auth_provider": 1},
            ).sort("username", 1).to_list(12), contacts)
            return [shown_person(user, contacts) for user in users]
    elif not staff:
        query["privacy_public_profile"] = True

    escaped = re.escape(needle)
    query["$or"] = [
        {"username": {"$regex": escaped, "$options": "i"}},
        {"display_name": {"$regex": escaped, "$options": "i"}},
    ]
    users = await db.users.find(
        query,
        {"_id": 0, "id": 1, "username": 1, "display_name": 1, "avatar_url": 1},
    ).sort("username", 1).to_list(12)
    return users


@router.post("")
async def admin_create_user(body: AdminUserCreate, me: dict = Depends(require_super())):
    db = get_db()
    if not body.send_invite:
        raise HTTPException(422, "Administrativ angelegte Konten müssen per E-Mail eingeladen werden, damit die Person selbst Passwort und Einwilligungen festlegt.")
    username = body.username.strip()
    email = str(body.email).lower().strip()
    if await username_taken(db, username) or await db.users.find_one({"email": email}, {"_id": 0, "id": 1}):
        raise HTTPException(status_code=409, detail="Benutzername oder E-Mail bereits vergeben")
    # Reserviert (#2700, Runde 5): „Spieler“, „Teilnehmer“ und „Loewe“ mit Ziffern auch hier nicht - Namen der Leitung darf
    # der Superadmin bewusst vergeben.
    if username_reserved_for_admin(username):
        raise HTTPException(status_code=409, detail=USERNAME_RESERVED)
    user_id = new_id()
    password_setup_required = True
    from services.onboarding import new_account_fields as onboarding_fields
    doc = {
        "id": user_id,
        **username_fields(username),
        "email": email,
        "password_hash": "!pending_invite",
        "display_name": body.display_name or username,
        "gender": body.gender,
        "role": body.role,
        "roles": [body.role],
        "user_type": "community_user",
        "is_active": body.is_active,
        "is_banned": False,
        "password_setup_required": password_setup_required,
        "invited_at": now_utc().isoformat() if password_setup_required else None,
        "privacy_public_profile": body.privacy_public_profile,
        "accepted_privacy": False,
        "accepted_terms": False,
        "consent_required": True,
        "newsletter_consent": False,
        # Stufe „Alles“ (#1204); eine Einladung hat keine Newsletter-Zustimmung - News & Events nur in der Glocke.
        "notification_preferences": new_account_preferences(False),
        "dm_privacy": "everyone",
        "favorite_games": [],
        # Rundgang (#2690): auch eingeladene Konten sehen ihn nach der ersten Anmeldung von selbst.
        **onboarding_fields(),
        "created_at": now_utc().isoformat(),
        "updated_at": now_utc().isoformat(),
        "created_by": me["id"],
    }
    try:
        await db.users.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(status_code=409, detail="Benutzername oder E-Mail bereits vergeben") from None
    await db.audit_logs.insert_one({
        "id": new_id(),
        "action": "user.create",
        "target_id": user_id,
        "actor_id": me["id"],
        "created_at": now_utc().isoformat(),
    })
    response = _clean(doc)
    if password_setup_required:
        invite = await _send_user_invite(doc, me)
        response.update(invite)
        await db.audit_logs.insert_one({
            "id": new_id(),
            "action": "user.invite",
            "target_id": user_id,
            "actor_id": me["id"],
            "created_at": now_utc().isoformat(),
        })
    return response


@router.post("/{user_id}/invite")
async def resend_user_invite(user_id: str, me: dict = Depends(require_super())):
    db = get_db()
    user = await db.users.find_one({"id": user_id}, private_projection())
    if not user:
        raise HTTPException(status_code=404, detail="Nutzer nicht gefunden")
    invite = await _send_user_invite(user, me)
    await db.users.update_one(
        {"id": user_id},
        {"$set": {"password_setup_required": True, "invited_at": now_utc().isoformat(), "updated_at": now_utc().isoformat()}},
    )
    await db.audit_logs.insert_one({
        "id": new_id(),
        "action": "user.invite",
        "target_id": user_id,
        "actor_id": me["id"],
        "created_at": now_utc().isoformat(),
    })
    return {"ok": True, **invite}


@router.get("/public-list")
async def list_public_users(
    q: str | None = None,
    limit: int = 2000,
    offset: int = 0,
    paged: bool = False,
    viewer: dict | None = Depends(get_optional_user),
):
    """Public listing of all users with public profile (community + members).

    Phase C: enriches each user with `profile_completeness`, `achievements_count`
    and `top_achievement` (highest tier earned, ignoring negatives).
    Land und Spiele folgen der Stufe aus „Privatsphäre“ je Betrachter - wie das öffentliche Profil (#2118).
    """
    db = get_db()
    ctx = await _viewer_context(db, viewer, "")
    query: dict = {"privacy_public_profile": True, "is_active": True, "is_banned": {"$ne": True}}
    needle = (q or "").strip()
    if needle:
        escaped = re.escape(needle)
        query["$or"] = [
            {"username": {"$regex": escaped, "$options": "i"}},
            {"display_name": {"$regex": escaped, "$options": "i"}},
        ]
    safe_limit = max(1, min(int(limit or 48), 2000 if not paged else 96))
    safe_offset = max(0, int(offset or 0))
    cursor = db.users.find(
        query,
        private_projection(),
    ).sort("created_at", -1)
    if paged:
        cursor = cursor.skip(safe_offset).limit(safe_limit)
    else:
        cursor = cursor.limit(safe_limit)
    total = await db.users.count_documents(query) if paged else 0
    users = await cursor.to_list(safe_limit)
    if not users:
        return {"items": [], "total": total, "limit": safe_limit, "offset": safe_offset} if paged else []
    user_ids = [u["id"] for u in users]
    # Memberships for is_club_member flag
    memberships = {m["user_id"]: m for m in await db.memberships.find(
        {"user_id": {"$in": user_ids}}, {"_id": 0}).to_list(2000)}
    # Achievements (excl. negative groups)
    neg_codes = [g["code"] async for g in db.achievement_groups.find(
        {"is_negative": True}, {"_id": 0, "code": 1})]
    group_map = {g["code"]: g async for g in db.achievement_groups.find({}, {"_id": 0})}
    awards = await db.user_achievements.find(
        {"user_id": {"$in": user_ids}, "group_code": {"$nin": neg_codes}},
        {"_id": 0}).to_list(20000)
    by_user: dict[str, list] = {}
    for a in awards:
        by_user.setdefault(a["user_id"], []).append(a)
    # Resolve tier metadata once
    tier_codes = list({a["tier_code"] for a in awards})
    tiers = {t["code"]: t for t in await db.achievements.find(
        {"code": {"$in": tier_codes}}, {"_id": 0}).to_list(2000)} if tier_codes else {}

    from badges import compute_profile_completeness, _level_name, _color_for_level
    xp_docs = {row["user_id"]: row async for row in db.user_xp.find({"user_id": {"$in": user_ids}}, {"_id": 0, "user_id": 1, "total": 1, "prestige": 1})}

    from services.achievement_visibility import _group_is_member_only, achievements_public, hides_secret, known_secrets, secret_codes
    from services.achievement_reach import countable
    # Geheimes als Top-Erfolg nur für alle, die es selbst gefunden haben - gezählt wird es trotzdem.
    secret_groups, _secret_tiers = await secret_codes(db)
    known = await known_secrets(db, viewer)
    out = []
    for u in users:
        score = compute_profile_completeness(u)
        row_ctx = {**ctx, "self": bool(viewer and viewer.get("id") == u["id"])}
        # „Erfolge öffentlich“ aus (#2118): in der Liste weder Zahl noch Top-Erfolg - außer für die Person und das Team.
        shown = achievements_public(u) or sees_hidden_achievements(viewer, u["id"])
        ua = by_user.get(u["id"], []) if shown else []
        top = None
        # Vereins-Erfolge (#2691) sind vereinsintern: als Top-Erfolg nur für die Person selbst.
        candidates = [a for a in ua if not hides_secret((tiers.get(a["tier_code"]) or {}).get("group_code"), secret_groups, known)
                      and (row_ctx["self"] or not (_group_is_member_only(group_map.get((tiers.get(a["tier_code"]) or {}).get("group_code")))
                                                   or (tiers.get(a["tier_code"]) or {}).get("member_only")))]
        if candidates:
            ua_sorted = sorted(candidates, key=lambda a: (a.get("level", 0), tiers.get(a["tier_code"], {}).get("points", 0)), reverse=True)
            t = tiers.get(ua_sorted[0]["tier_code"])
            if t:
                from services.achievement_names import form_of, name_for
                top = {
                    "code": t["code"],
                    # Der Name in der Form der Person („Schneekönigin“) - ihre Einstellung steht nicht in der Liste.
                    "name": name_for(t, form_of(u)),
                    "level": t["level"],
                    "level_name": _level_name(t["level"], group_map.get(t.get("group_code"))),
                    "level_color": _color_for_level(t["level"]),
                    "points": t.get("points", 0),
                    "icon": t.get("icon"),
                }
        out.append({
            "id": u["id"], "username": u["username"], "display_name": u.get("display_name"),
            # Land und Spiele (#2118): die Stufe aus „Privatsphäre“ gegen den Betrachter.
            "avatar_url": u.get("avatar_url"), "country": _visible_field(u, "country", True, row_ctx),
            "favorite_games": (u.get("favorite_games") or []) if _field_visible(u, "favorite_games", True, row_ctx) else [],
            "is_club_member": is_active_member(memberships.get(u["id"])),
            "user_type": derived_user_type(u, memberships.get(u["id"])),
            "created_at": u.get("created_at"),
            "profile_completeness": score,
            # Gezählt wie „N Erfolge freigeschaltet“ auf der Erfolge-Seite und wie Sammler (#2339): ohne Negatives und
            # ohne nicht mehr Erreichbares (services/achievement_reach.countable).
            "achievements_count": sum(1 for a in ua if countable(tiers.get(a["tier_code"]), group_map.get((tiers.get(a["tier_code"]) or {}).get("group_code")))),
            "top_achievement": top,
            "achievement_level": level_view((xp_docs.get(u["id"]) or {}).get("total", 0), (xp_docs.get(u["id"]) or {}).get("prestige", 0)),
        })
    if paged:
        return {"items": out, "total": total, "limit": safe_limit, "offset": safe_offset}
    return out


# `:path`, weil ältere Benutzernamen einen Schrägstrich enthalten können (#2126) - ihr Profil bleibt so erreichbar.
@router.get("/public/{username:path}")
async def get_public_profile(username: str, view_as: str | None = None, viewer: dict | None = Depends(get_optional_user)):
    if not can_be_a_username(username):
        raise HTTPException(status_code=404, detail="Spieler nicht gefunden")
    db = get_db()
    # Exakt zuerst, dann jede Schreibweise (#2126): auch bei alten Doppelten („Max“, „max“) bleibt jedes Profil erreichbar.
    # Ein in den letzten 90 Tagen geänderter Name führt zum neuen (#2700) - die Seite stellt dann die Adresse um.
    owner_id = await username_owner_id(db, username)
    u = await db.users.find_one({"id": owner_id}, private_projection("email")) if owner_id else None
    if not u or u.get("is_active") is False or u.get("is_banned") is True:
        raise HTTPException(status_code=404, detail="Spieler nicht gefunden")
    # „So sehen dich andere“ (#1149): das eigene Profil so, wie es jemand ohne Anmeldung sieht - nur was die
    # Privatsphäre allen zeigt. Gilt nur für die Person selbst; für alle anderen ändert der Schalter nichts.
    if view_as == "public" and viewer and viewer.get("id") == u.get("id"):
        viewer = None
    public = bool(u.get("privacy_public_profile"))
    # Die Stufen Community/Verein/Nur Admins/Privat gelten je Betrachter - nicht nur „öffentlich oder nichts“.
    ctx = await _viewer_context(db, viewer, u["id"])
    from services.platform_links import disabled_platforms
    ctx["off"] = disabled_platforms(await db.settings.find_one({"id": "branding"}, {"_id": 0, "disabled_platforms": 1}))
    # Membership data
    membership = await db.memberships.find_one({"user_id": u["id"]}, {"_id": 0})
    is_member = bool(membership and membership.get("member_status") in ("active", "honorary"))
    if not public:
        raise HTTPException(status_code=404, detail="Spieler nicht gefunden")
    public_member = None
    if is_member:
        # Die interne Vereinsrolle bleibt in der Verwaltung und im eigenen Mitgliederbereich (#2118).
        public_member = {
            "membership_type": membership.get("membership_type"),
            "member_since": membership.get("member_since"),
            "member_number": membership.get("member_number") if membership.get("show_member_number_publicly") else None,
        }
    from services.platform_links import PLATFORMS as LINK_PLATFORMS, verified_platforms
    # Base profile (always visible)
    base = {
        "id": u["id"],
        "username": u["username"], "display_name": u.get("display_name"),
        "avatar_url": u.get("avatar_url"), "banner_url": u.get("banner_url"),
        "bio": u.get("bio") if public else None,
        # Keine Systemrolle (#2126): sie sagt Fremden, wer welche Rechte hat - die Verwaltung sieht sie unter „Alle Benutzer“.
        "created_at": u.get("created_at"),
        "birth_date": _visible_field(u, "birth_date", public, ctx),
        "country": _visible_field(u, "country", public, ctx),
        "city": _visible_field(u, "city", public, ctx),
        "discord_name": _visible_field(u, "discord", public, ctx),
        "twitch_handle": _visible_field(u, "twitch", public, ctx),
        "youtube_handle": _visible_field(u, "youtube", public, ctx),
        "instagram_handle": _visible_field(u, "instagram", public, ctx),
        "tiktok_handle": _visible_field(u, "tiktok", public, ctx),
        "x_handle": _visible_field(u, "x", public, ctx),
        "steam_id": _visible_field(u, "steam", public, ctx),
        "epic_id": _visible_field(u, "epic", public, ctx),
        "psn_id": _visible_field(u, "psn", public, ctx),
        "xbox_id": _visible_field(u, "xbox", public, ctx),
        "nintendo_fc": _visible_field(u, "nintendo", public, ctx),
        "ea_id": _visible_field(u, "ea", public, ctx),
        "riot_id": _visible_field(u, "riot", public, ctx),
        "battlenet_id": _visible_field(u, "battlenet", public, ctx),
        "faceit_handle": _visible_field(u, "faceit", public, ctx),
        "startgg_handle": _visible_field(u, "startgg", public, ctx),
        "roblox_handle": _visible_field(u, "roblox", public, ctx),
        "osu_handle": _visible_field(u, "osu", public, ctx),
        "lichess_handle": _visible_field(u, "lichess", public, ctx),
        "github_handle": _visible_field(u, "github", public, ctx),
        "kick_handle": _visible_field(u, "kick", public, ctx),
        "reddit_handle": _visible_field(u, "reddit", public, ctx),
        "spotify_handle": _visible_field(u, "spotify", public, ctx),
        "threads_handle": _visible_field(u, "threads", public, ctx),
        "facebook_handle": _visible_field(u, "facebook", public, ctx),
        "linkedin_handle": _visible_field(u, "linkedin", public, ctx),
        "snapchat_handle": _visible_field(u, "snapchat", public, ctx),
        "pinterest_handle": _visible_field(u, "pinterest", public, ctx),
        "telegram_handle": _visible_field(u, "telegram", public, ctx),
        "wargaming_handle": _visible_field(u, "wargaming", public, ctx),
        "bungie_handle": _visible_field(u, "bungie", public, ctx),
        "mastodon_handle": _visible_field(u, "mastodon", public, ctx),
        "bluesky_handle": _visible_field(u, "bluesky", public, ctx),
        "main_platform": _visible_field(u, "main_platform", public, ctx),
        "main_platforms": (u.get("main_platforms") or []) if _field_visible(u, "main_platforms", public, ctx) else [],
        "input_devices": (u.get("input_devices") or []) if _field_visible(u, "input_devices", public, ctx) else [],
        "preferred_role": _visible_field(u, "preferred_role", public, ctx),
        "gaming_subscriptions": _visible_field(u, "gaming_subscriptions", public, ctx),
        "favorite_games": (u.get("favorite_games") or []) if _field_visible(u, "favorite_games", public, ctx) else [],
        "website": _visible_field(u, "website", public, ctx),
        "show_twitch_embed": bool(u.get("show_twitch_embed")) if public else False,
        "privacy_public_profile": public,
        "is_club_member": is_member,
        "user_type": "club_member" if is_member else "community_user",
        "membership": public_member,
        # Verknüpfte Konten (#260): das Häkchen, nie die Plattform-Kennung.
        "verified_platforms": [p for p in verified_platforms(u) if _field_visible(u, LINK_PLATFORMS[p]["visibility"], public, ctx)],
    }
    # Die verknüpften Konten mit offizieller Adresse - nur die Plattformen, deren Feld sichtbar ist.
    from services.platform_links import linked_accounts
    base["linked_accounts"] = await linked_accounts(db, u["id"], base["verified_platforms"])
    # Spiel-Ränge aus den Rangfragen (#2243): aus den Discord-Rollen des verknüpften Kontos - nur wo Discord sichtbar ist
    # und die Person „Spiel-Ränge im Profil zeigen“ nicht ausgeschaltet hat (dann sieht nur sie selbst sie).
    from services.discord_game_ranks import LINK_FIELD as GAME_RANKS_FIELD, game_ranks_public, profile_ranks
    shows_game_ranks = "discord" in base["verified_platforms"] and (game_ranks_public(u) or ctx.get("self"))
    discord_link = await db.platform_links.find_one({"user_id": u["id"], "platform": "discord"}, {"_id": 0, GAME_RANKS_FIELD: 1}) \
        if shows_game_ranks else None
    base["game_ranks"] = profile_ranks(discord_link)
    # Vereinsprofil (#1267): nur ein Hinweis „Vereinsmitglied · Funktion“ mit Link - Adresse und öffentliche Funktion des
    # verbundenen, aktiven Vereinsprofils. Kein Zusammenführen, nichts Privates aus der Vereinsakte.
    # Nur bei aktiver Mitgliedschaft (Review #1267): ein noch aktives redaktionelles Profil nach dem Austritt zeigt nichts.
    base.update(await _club_profile_hint(db, u["id"]) if is_member else {"club_profile_slug": None, "club_role_title": None})
    # Ehrungen (#848): nur mit Freigabe des Vereins und dem Schalter der Person - aus dem Zwischenstand, nie live aus Dolibarr.
    from services.dolibarr_honours import public_honours
    base["honours"] = await public_honours(db, u["id"])
    if viewer:
        from services.friend_service import relationship_status
        base["relationship"] = await relationship_status(db, viewer.get("id"), u["id"])
        base["can_message"] = viewer.get("id") != u["id"]
    # Achievements v4 (group-aware) — flat list of awarded tiers
    user_id = u["id"]
    # „Erfolge öffentlich“ aus (#619, #2118): Fremde sehen keine Erfolge und keine Zahl - die Person selbst und das
    # Admin-Team schon (wie GET /api/achievements/user/{id}).
    from services.achievement_visibility import achievements_public
    achievements_hidden = not achievements_public(u) and not sees_hidden_achievements(viewer, user_id)
    ua = [] if achievements_hidden else await db.user_achievements.find({"user_id": user_id}, {"_id": 0})\
        .sort("earned_at", -1).to_list(500)
    tier_map = {t["code"]: t async for t in db.achievements.find({}, {"_id": 0})}
    group_map = {g["code"]: g async for g in db.achievement_groups.find({}, {"_id": 0})}
    # Erfolgsnamen in der Form der Person („Schneekönigin“) - die Einstellung selbst steht nicht in der Antwort.
    from services import achievement_names
    from services.achievement_visibility import hides_secret, known_secrets, secret_codes
    name_form = achievement_names.form_of(u)
    # Geheimes steht nur für alle in der Liste, die es selbst gefunden haben - gezählt wird es trotzdem.
    secret_groups, _secret_tiers = await secret_codes(db)
    known = await known_secrets(db, viewer) if ua and secret_groups else None
    badges = []
    concealed = []
    for a in ua:
        t = tier_map.get(a["tier_code"])
        g = group_map.get(a.get("group_code")) if a.get("group_code") else None
        if not t:
            continue
        is_negative = bool(g and g.get("is_negative"))
        (concealed if hides_secret(t.get("group_code"), secret_groups, known) else badges).append({
            **achievement_names.personal(t, name_form),
            "description": "Geheimes Fun-/Negative-Achievement freigeschaltet." if is_negative else t.get("description"),
            "condition_key": None if is_negative else t.get("condition_key"),
            "progress_target": None if is_negative else t.get("progress_target"),
            "is_negative": is_negative,
            "secret": is_negative,
            "earned_at": a["earned_at"],
            "group_name": achievement_names.name_for(g, name_form) if g else None,
            "group_category": g.get("category") if g else None,
            "group_accent": brand_or_default(g.get("accent_color"), None) if g else None,
        })
    total_points = sum(b.get("points", 0) for b in badges + concealed if not b.get("is_negative"))
    achievement_level = await xp.view(user_id)
    from services.awards import EMBLEM_FIELD, featured_emblems
    # Tournament participation (only if public)
    tournaments = []
    f1_bests = []
    teams = []
    awards = []
    league_history = []
    league_overall = []
    league_current = []
    league_moments = []
    stats = {"tournaments": 0, "wins": 0, "top3": 0, "matches_played": 0, "matches_won": 0,
             "fast_laps": 0, "pole_positions": 0, "badges": len(badges) + len(concealed), "points": total_points,
             "level": achievement_level["level"],
             "twitch_live_sessions": int(u.get("twitch_live_sessions_count") or 0),
             "twitch_stream_minutes": int(u.get("twitch_stream_minutes") or 0)}
    if public:
        # Vereinsinterne Erfolge (#2516, #2521): die Person selbst sieht alles, Vereinsmitglieder dazu Internes (Schalter der
        # Person), alle anderen nur Öffentliches - für Referenzen, Trophäen, Teilnahmen, Bestzeiten, Zahlen und Liga dieselbe Regel.
        # Ein Scope je Anfrage: sein Merker entscheidet jede Stufe, Season und Liga einmal, nicht je Eintrag.
        from services.profile_visibility import PUBLIC, scope_for, sees_listed_challenge, sees_listed_tournament
        profile_scope = await scope_for(viewer, u)
        references = await personal_profile_references(u, scope=profile_scope)
        # Season-Historie (F.2, #1627): wo die Person eingesetzt war - Liga N, Platz, Meister; nur Seasons, die der Betrachter sieht.
        from services.league_history import for_player
        league_history = await for_player(db, user_id, viewer, scope=profile_scope)
        # Aktuelle Ligen (#1630): Co-Teams der Person in laufenden Staffeln mit Liga N, Platz von N, Zone und nächstem Spiel - nach
        # derselben Regel (Gäste nur Öffentliches, Mitglieder bei eingeschaltetem Schalter dazu Internes mit Etikett).
        from services import league_current as current_service
        league_current = await current_service.for_player(db, user_id, viewer, scope=profile_scope)
        # Gastteams (#1665): die Plakette am Co-Team, wie in Tabelle und Spielplan.
        from services import league_guests

        await league_guests.mark(db, league_current)
        # Saisonende-Moment (#1639): je Co-Team der jüngste bestätigte Ausgang (Aufstieg, Abstieg, Meister) als Hinweis.
        from services import league_moments as moment_service
        league_moments = await moment_service.for_player(db, user_id, viewer, scope=profile_scope)
        # Gesamtwertung über Seasons (F.5, #2215): Platz in der Spielerwertung je Zeitraum und Liga N.
        from services import league_overall as overall_service
        league_overall = await overall_service.for_player(db, user_id, viewer, scope=profile_scope)
        # Auszeichnungen (#230): Banner und Trophäen aus veröffentlichten Turnieren - nach derselben Regel wie die Referenzen.
        from services.awards import awards_for_user
        awards = await awards_for_user(db, user_id, scope=profile_scope)
        regs = await db.tournament_registrations.find({"user_id": user_id}, {"_id": 0}).to_list(200)
        t_ids = list({r["tournament_id"] for r in regs})
        tournaments_raw = await db.tournaments.find(
            {"id": {"$in": t_ids}}, {"_id": 0, "title": 1, "slug": 1, "game_id": 1, "format": 1,
             "status": 1, "start_date": 1, "id": 1, "visibility": 1, "is_public": 1,
             "league_context": 1}).to_list(200)
        t_map = {t["id"]: t for t in tournaments_raw if await sees_listed_tournament(profile_scope, t)}
        game_ids = list({t.get("game_id") for t in t_map.values() if t.get("game_id")})
        games = await db.games.find(
            {"id": {"$in": game_ids}}, {"_id": 0, "id": 1, "name": 1, "slug": 1, "kind": 1, "parent_game_id": 1, "short_name": 1, "plaque_color": 1}).to_list(200)
        parent_ids = list({g.get("parent_game_id") for g in games if g.get("parent_game_id")})
        parents = {}
        if parent_ids:
            parents = {g["id"]: g for g in await db.games.find({"id": {"$in": parent_ids}}, {"_id": 0, "id": 1, "name": 1, "slug": 1, "short_name": 1}).to_list(200)}
        for g in games:
            game_plaque.attach(g)  # Spiel-Plakette (#1317)
            parent = parents.get(g.get("parent_game_id"))
            name = (g.get("name") or "").strip()
            parent_name = ((parent or {}).get("name") or "").strip()
            if g.get("kind") == "edition" and parent_name and name and not name.lower().startswith(f"{parent_name.lower()}:") and name.lower() != parent_name.lower():
                g["display_name"] = f"{parent_name}: {name}"
            else:
                g["display_name"] = name
        g_map = {g["id"]: g for g in games}
        visible_reg_ids = []
        for r in regs:
            t = t_map.get(r["tournament_id"])
            # Eine Ablehnung ist keine Teilnahme (#2113) - und bliebe sonst stehen, nachdem die Person sie weggenommen hat.
            if not t or r.get("status") == "rejected":
                continue
            visible_reg_ids.append(r["id"])
            final_pos = r.get("final_position")
            tournaments.append({
                "id": t["id"], "slug": t.get("slug"), "title": t.get("title"),
                "status": t.get("status"), "start_date": t.get("start_date"),
                "game": g_map.get(t.get("game_id")),
                "final_position": final_pos, "registration_status": r.get("status"),
                **({"league_label": league_label(t)} if is_league_staffel(t) else {}),
                "internal": not await sees_listed_tournament(PUBLIC, t),
            })
            if is_league_staffel(t):
                continue  # Liga (docs/LIGA.md): gelistet und gekennzeichnet, aber nicht bei Turnieren/Siegen/Top 3
            stats["tournaments"] += 1
            if final_pos == 1:
                stats["wins"] += 1
            if final_pos and final_pos <= 3:
                stats["top3"] += 1
        # Match stats use the canonical projection so Stage/FFA results count too.
        canonical_matches = await registration_match_snapshot(db, visible_reg_ids, limit=500)
        match_summary = registration_match_summary(canonical_matches, set(visible_reg_ids))
        stats.update(match_summary)
        # F1 / Fast Lap
        from routes.f1_routes import _ms_to_time_str
        # Bestzeit je Strecke und Pole aus der einen Rangfunktion (#1584): nur gewertete Zeiten (keine ungültigen, keine
        # Vereins-Referenz), Strafe eingerechnet, bei Gleichstand liegt die früher gefahrene Zeit vorn.
        from services.fastlap_standings import load_laps, official_query, rank_laps
        all_laps = await db.f1_lap_times.find(
            official_query({"user_id": user_id}),
            {"_id": 0, "track_id": 1, "challenge_id": 1}).to_list(2000)
        c_ids_f1_all = list({lap["challenge_id"] for lap in all_laps})
        challenges_raw = await db.f1_challenges.find(
            {"id": {"$in": c_ids_f1_all}},
            {"_id": 0, "id": 1, "title": 1, "slug": 1, "status": 1, "visibility": 1},
        ).to_list(200)
        chall_docs = {c["id"]: c for c in challenges_raw if await sees_listed_challenge(profile_scope, c)}
        all_laps = [lap for lap in all_laps if lap.get("challenge_id") in chall_docs]
        stats["fast_laps"] = len(all_laps)
        track_challenge = {lap["track_id"]: lap["challenge_id"] for lap in all_laps if lap.get("track_id")}
        track_docs = {t["id"]: t for t in await db.f1_tracks.find(
            {"id": {"$in": list(track_challenge.keys())}},
            {"_id": 0, "id": 1, "name": 1, "country": 1}).to_list(200)}
        # Alle gewerteten Zeiten dieser Strecken in einer Abfrage (#2521) statt einer je Strecke - mit internen Bestzeiten für Mitglieder
        # wüchse die Seite sonst mit jeder Strecke. Dieselben Zeiten wie ``official_times`` je Strecke.
        times_by_track: dict[tuple[str, str], list[dict]] = {}
        if track_challenge:
            for lap in await load_laps(db, official_query({"challenge_id": {"$in": sorted(set(track_challenge.values()))},
                                                           "track_id": {"$in": sorted(track_challenge)}})):
                times_by_track.setdefault((lap.get("challenge_id"), lap.get("track_id")), []).append(lap)
        for tid, cid in track_challenge.items():
            tr = track_docs.get(tid)
            if not tr:
                continue
            ranked = rank_laps(times_by_track.get((cid, tid), []))
            own = next((row for row in ranked if row["user_id"] == user_id), None)
            if not own:
                continue
            is_p1 = own["rank"] == 1
            if is_p1:
                stats["pole_positions"] += 1
            # Profile ohne Nullen (#1268): ein Fast-Lap-Platz 1 bis 3 je Strecke zählt beim Podium mit.
            if own["rank"] <= 3:
                stats["top3"] += 1
            f1_bests.append({
                "track": tr, "challenge": chall_docs.get(cid),
                "time_ms": own["effective_ms"],
                "time_str": _ms_to_time_str(own["effective_ms"]),
                "is_leader": is_p1,
                "internal": not await sees_listed_challenge(PUBLIC, chall_docs.get(cid)),
            })
        f1_bests.sort(key=lambda x: x["time_ms"])
        # Teams
        team_ids = [tm["team_id"] for tm in await db.team_members.find(
            {"user_id": user_id}, {"_id": 0}).to_list(50)]
        teams = await db.teams.find(
            {"$or": [{"id": {"$in": team_ids}}, {"member_ids": user_id}], "is_public": {"$ne": False}},
            # Nur was die Team-Kachel zeigt (#2126): der Rest des Team-Eintrags gehört auf die Teamseite.
            {"_id": 0, "id": 1, "name": 1, "tag": 1, "logo_url": 1, "description": 1},
        ).to_list(50)
    return {
        **base,
        "badges": badges,
        "achievements_hidden": achievements_hidden,
        "stats": stats,
        "achievement_level": achievement_level,
        "tournaments": tournaments,
        "f1_bests": f1_bests,
        "teams": teams,
        "references": references,
        "awards": awards,
        "league_history": league_history,
        "league_overall": league_overall,
        "league_current": league_current,
        "league_moments": league_moments,
        "featured_award": next((award for award in awards if award["id"] == u.get("featured_award_id")), None),
        # Titel neben dem Namen (F.4, #2214): eine Belohnung der Art „Titel“, die die Person gewählt hat.
        "featured_title": next((award for award in awards if award["id"] == u.get("featured_title_award_id")), None),
        # Bis zu drei Embleme neben dem Namen (Nr. 34c, #2425): nur aus den Auszeichnungen oben, die dieser Betrachter sieht
        # (#2516: für Gäste nur öffentliche) - nie Ruhendes.
        "featured_emblems": featured_emblems(awards, u.get(EMBLEM_FIELD)),
    }


async def _club_profile_hint(db, user_id: str) -> dict:
    """``club_profile_slug`` und ``club_role_title`` des Vereinsprofils, das mit dem Konto verbunden ist (#1267) - leer
    ohne Verbindung oder bei einem ausgeblendeten Vereinsprofil. Die Funktion wie auf der Vereinsseite: Vorstandsposten vor
    der redaktionellen Rolle."""
    from services.club_board_titles import board_titles_by_profile_id

    rows = await db.club_member_profiles.find(
        {"user_id": user_id, "is_active": {"$ne": False}, "slug": {"$nin": [None, ""]}}, {"_id": 0},
    ).sort([("order_index", 1), ("display_name", 1)]).to_list(5)
    if not rows:
        return {"club_profile_slug": None, "club_role_title": None}
    titles = await board_titles_by_profile_id(db)
    row = next((item for item in rows if item["id"] in titles), rows[0])
    # Wie die Vereinsseite (membership_routes._public_profile): Vorstandsposten vor der redaktionellen Rolle.
    return {"club_profile_slug": row["slug"], "club_role_title": titles.get(row["id"]) or row.get("role_title") or "Mitglied"}


@router.get("/{user_id}")
async def get_user(user_id: str, me: dict = Depends(get_current_user)):
    db = get_db()
    if me["id"] != user_id:
        # Das ganze Konto (Namen, Geburtsdatum, Wohnort, Spiele-Kennungen, Einstellungen, Mitgliedschaft) braucht nur
        # die Vereinsverwaltung, etwa beim Verknüpfen in der Mitgliederliste. Alle anderen nutzen das öffentliche
        # Profil. Die Prüfung kommt vor der Suche, damit die Antwort nicht verrät, ob es das Konto gibt.
        await require_area("club", "system")(me)
    u = await db.users.find_one({"id": user_id}, private_projection())
    if not u:
        raise HTTPException(status_code=404, detail="Nutzer nicht gefunden")
    await _attach_membership(u)
    return u


async def _check_game_id_formats(db, user_id: str, game_ids: dict | None) -> None:
    """Format und Auswahl je Spiel (#2204): Nur neue Werte müssen passen, ein alter hält das Speichern nicht auf. Ohne Vorgabe am Spiel keine
    Prüfung."""
    if not game_ids:
        return
    from routes.tournament_common import _enrich_game_identity
    from services.league_roster import field_problem

    stored = ((await db.users.find_one({"id": user_id}, {"_id": 0, "game_ids": 1})) or {}).get("game_ids") or {}
    slugs = sorted(game_ids)
    for game in await db.games.find({"slug": {"$in": slugs}}, {"_id": 0}).to_list(len(slugs) + 1):
        values = game_ids.get(game.get("slug")) or {}
        enriched = await _enrich_game_identity(db, game)
        for item in (enriched or {}).get("effective_player_id_fields") or []:
            value = str(values.get(item.get("key")) or "").strip()
            if not value or value == str((stored.get(game.get("slug")) or {}).get(item.get("key")) or "").strip():
                continue
            problem = field_problem(item, value)
            if problem:
                raise HTTPException(status_code=422, detail=problem)


# Die Felder unter Einstellungen → Privatsphäre (#2338): wer eines davon selbst speichert, hat sich um seine
# Privatsphäre gekümmert („Datenbewusst“).
PRIVACY_SETTING_FIELDS = frozenset({
    "privacy_public_profile", "privacy_achievements_public", "privacy_rank_ups_public", "privacy_game_ranks_public",
    "privacy_season_finds_public",
    "privacy_friends_see_registrations", "privacy_members_see_internal", "profile_visibility", "dm_privacy",
})


@router.put("/me")
@router.patch("/me")
async def update_me(
    body: UserUpdate,
    me: dict = Depends(get_current_user),
    x_expected_user_id: str | None = Header(default=None),
):
    # Speicher-Warteschlange (#1048, #1061): Web und App nennen das Konto, für das die Änderung gedacht ist. Ist
    # inzwischen ein anderes angemeldet (anderer Tab, Kontowechsel), wird nichts geschrieben - ein leerer Wert auch nicht.
    # Ohne Header wie bisher.
    if x_expected_user_id is not None and x_expected_user_id != me["id"]:
        raise HTTPException(409, "Du bist inzwischen mit einem anderen Konto angemeldet – die Änderung wurde nicht gespeichert.")
    db = get_db()
    raw = body.model_dump(exclude_unset=True)
    updates = {k: v for k, v in raw.items() if v is not None or k in USER_NULLABLE_FIELDS}
    _check_profile_texts(updates, me)
    # Wortfilter (#417): Bio, Anzeigename und bevorzugte Rolle werden vor dem Speichern geprüft.
    from services import word_filter
    for field in ("bio", "display_name", "preferred_role"):
        if updates.get(field):
            await word_filter.screen_field(db, updates[field], kind=field, user_id=me["id"], ref_id=me["id"])
    await _check_game_id_formats(db, me["id"], updates.get("game_ids"))
    if "followed_game_ids" in updates:
        # Neue Turniere (#3298): nur Spiele aus dem Katalog, ein archiviertes nicht neu.
        from services.tournament_openings import clean_followed_game_ids
        stored = await db.users.find_one({"id": me["id"]}, {"_id": 0, "followed_game_ids": 1}) or {}
        try:
            updates["followed_game_ids"] = await clean_followed_game_ids(db, updates["followed_game_ids"], stored.get("followed_game_ids"))
        except ValueError as exc:
            raise HTTPException(422, str(exc))
    updates = _normalize_social_updates(updates)
    if "notification_preferences" in updates:
        updates["notification_preferences"] = _normalize_notification_preferences(updates.get("notification_preferences"))
    if "quiet_hours" in updates:
        updates["quiet_hours"] = await _merged_quiet_hours(db, me["id"], updates["quiet_hours"])
    if not updates:
        await _attach_membership(me)
        return me
    updates["updated_at"] = now_utc().isoformat()
    # Datenbewusst (#2338): eine Privatsphäre-Einstellung, die die Person selbst speichert - nicht die Voreinstellung
    # der Registrierung. Web und App schicken nur geänderte Felder.
    if PRIVACY_SETTING_FIELDS & set(updates):
        updates["privacy_reviewed_at"] = updates["updated_at"]
    # Auf dem Laufenden: die Benachrichtigungen selbst gespeichert - die Vorgaben der Registrierung zählen nicht.
    if "notification_preferences" in updates:
        updates["notification_prefs_saved_at"] = updates["updated_at"]
    # Verknüpfte Konten (#260): wer das Feld von Hand ändert, verliert das Häkchen - der Text bleibt.
    # Verglichen wird mit dem gespeicherten Stand, nicht mit dem Sitzungsobjekt.
    from services.platform_links import changed_verified_platforms, unlink
    current = await db.users.find_one({"id": me["id"]}, {"_id": 0, "platform_verified": 1, "discord_name": 1, "twitch_handle": 1, "steam_id": 1}) or {}
    dropped = changed_verified_platforms(updates, current)
    await db.users.update_one({"id": me["id"]}, {"$set": updates})
    for platform in dropped:
        await unlink(db, me["id"], platform)
    # Sprinter (#615): wann das Profil zum ersten Mal vollständig war.
    from services.member_activity import note_profile_completion
    await note_profile_completion(db, me["id"])
    # Erfolge rund ums Profil (Vollständigkeit, Bild und Banner, Konten) prüft die Warteschlange gleich danach - der
    # Lese-Abruf der Vollständigkeit vergibt seit #1296 nichts mehr.
    from services.achievement_queue import request_evaluation
    await request_evaluation([me["id"]], "profile_update", sources={"profile"})
    u = await db.users.find_one({"id": me["id"]}, private_projection())
    await _attach_membership(u)
    return u


@router.get("/me/duty")
async def get_my_duty(desks: bool = Query(False), me: dict = Depends(get_current_user)):
    """„Mein Dienst“ (#1352): eigene Helfer-Einsätze (heute zuerst), offene Meldungen für die Moderation und - für die
    Turnierleitung - die Turniere von heute. Spieler ohne Dienst bekommen leere Listen. ``desks=1``: dazu die Leitstände je Season
    (E.4) - nur die Seite „Mein Dienst“ fragt danach."""
    from services.duty import duty_overview
    return await duty_overview(get_db(), me, desks=desks)


@router.get("/me/duty-rosters")
async def get_my_duty_rosters(me: dict = Depends(get_current_user)):
    """Nur die Dienstpläne aus „Mein Dienst“ (#2635): je Event mit veröffentlichtem eigenem Dienst eine Zeile - dieselbe wie unter
    ``rosters`` in ``/me/duty``. Für die App, die nicht die ganze Übersicht braucht. ``shift_wishes`` (#2718): laufende Abfragen
    der Schicht-Wünsche, zu denen die Person eingeladen ist - eine eigene Liste, damit die Zeilen von ``rosters`` bleiben, wie sie sind."""
    from services.duty_roster import my_roster_rows
    from services.duty_shift_wishes import open_rows
    return {"rosters": await my_roster_rows(get_db(), me), "shift_wishes": await open_rows(get_db(), me)}


@router.get("/me/level")
async def get_my_level(me: dict = Depends(get_current_user)):
    """Der eigene Level-Stand (#617): XP, Level 1–60, Titel, Prestige - für Profil, Dashboard und Level-up."""
    await xp.rebuild(me["id"])
    return await xp.own_view(me["id"])


@router.post("/me/prestige")
async def prestige_me(me: dict = Depends(get_current_user)):
    """Prestige (#617): ab Level 60, freiwillig - ein Stern, Level zurück auf 1, Erfolge bleiben; 24 Stunden rücknehmbar."""
    try:
        return await xp.prestige(me["id"])
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.post("/me/prestige/undo")
async def undo_prestige_me(me: dict = Depends(get_current_user)):
    try:
        return await xp.undo_prestige(me["id"])
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.get("/me/notification-preferences")
async def get_my_notification_preferences(me: dict = Depends(get_current_user)):
    db = get_db()
    user = await db.users.find_one({"id": me["id"]}, private_projection())
    if not user:
        raise HTTPException(404, "Nutzer nicht gefunden.")
    payload = public_preferences_payload(user)
    # Sammel-Mail (#1662): der eigene Rhythmus, die Vorgabe der Verwaltung und wann sie kommt.
    from services import mail_digest
    payload["mail_digest"] = mail_digest.settings_payload(user, await mail_digest.load_settings(db))
    # Discord als Kanal (#567): nur mit verknüpftem Konto; nach einer abgelehnten Direktnachricht steht der Klickweg.
    from services.discord_dm import dm_state
    payload["discord"] = await dm_state(db, user)
    return payload


@router.put("/{user_id}")
@router.patch("/{user_id}")
async def admin_update_user(user_id: str, body: AdminProfileReset,
                             me: dict = Depends(require_area("club"))):
    """Profil eines anderen Kontos (#2118): nur Anzeigename, Bio, Avatar und Banner zurücksetzen (Moderation), mit Grund
    im Protokoll. Einwilligungen, Datenschutz-Schalter, Rollen und Sicherheitsfelder ändert nur die Person selbst;
    Superadmin-Konten fasst nur ein Superadmin an."""
    db = get_db()
    fields = sorted(set(body.reset))
    # Das eigene Profil ändert man im eigenen Profil (#2112) - hier nur fremde Konten.
    if user_id == me.get("id"):
        raise HTTPException(status_code=403, detail="Das eigene Profil änderst du unter „Einstellungen“, nicht hier.")
    target = await db.users.find_one({"id": user_id}, {"_id": 0, "id": 1, "role": 1})
    if not target:
        raise HTTPException(status_code=404, detail="Nutzer nicht gefunden")
    if target.get("role") == "superadmin" and me.get("role") != "superadmin":
        raise HTTPException(status_code=403, detail="Superadmin-Konten ändert nur ein Superadmin.")
    now = now_utc().isoformat()
    await db.users.update_one({"id": user_id}, {"$set": {**{field: None for field in fields}, "updated_at": now}})
    await db.audit_logs.insert_one({
        "id": new_id(), "action": "user.admin_profile_reset", "target_id": user_id, "actor_id": me["id"],
        # Ohne die alten Werte: Name und Bio wären sonst eine Kopie, die beim Löschen des Kontos stehen bliebe.
        "data": {"fields": fields, "reason": body.reason},
        "created_at": now,
    })
    # Die Person erfährt es (#2112): was zurückgesetzt wurde und warum - in der Glocke, nicht abbestellbar per Thema.
    from services.user_notifications import create_user_notification

    labels = ", ".join(PROFILE_RESET_LABELS[field] for field in fields)
    try:
        await create_user_notification(
            user_id, title="Dein Profil wurde angepasst",
            body=f"Die Vereinsverwaltung hat zurückgesetzt: {labels}. Grund: {body.reason}",
            url="/mein-bereich/profil", kind="moderation", meta={"fields": fields},
        )
    except Exception:  # noqa: BLE001 - die Meldung darf das Zurücksetzen nicht aufhalten
        logger.exception("Benachrichtigung zum Profil-Zurücksetzen fehlgeschlagen")
    u = await db.users.find_one({"id": user_id}, private_projection())
    return u


PROFILE_RESET_LABELS = {"display_name": "Anzeigename", "bio": "Bio", "avatar_url": "Profilbild", "banner_url": "Banner"}


BAN_REASON_MIN_LENGTH = 5
BAN_PROTECTED_DETAIL = "Konten mit Adminbereich oder Admin-Rolle bannt und entbannt nur der Superadmin."


class BanBody(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


async def _ban_target(db, user_id: str, me: dict, *, banning: bool = False) -> dict:
    """Wen die Vereinsverwaltung bannen oder entbannen darf: jedes Konto ohne Adminbereich und ohne
    Admin-Rolle. Alles andere entscheidet der Superadmin. Superadmin-Konten bannt niemand (#1350) -
    auch kein anderer Superadmin; zuerst wird die Rolle geändert."""
    from services.permissions import SUPERADMIN_BAN_DETAIL, ban_protected

    target = await db.users.find_one({"id": user_id}, {"_id": 0, "id": 1, "role": 1, "areas": 1, "is_banned": 1,
                                                       "email": 1, "display_name": 1, "username": 1})
    if not target:
        raise HTTPException(status_code=404, detail="Nutzer nicht gefunden")
    if banning and target.get("role") == "superadmin":
        raise HTTPException(status_code=403, detail=SUPERADMIN_BAN_DETAIL)
    if me.get("role") != "superadmin" and await ban_protected(target, db):
        raise HTTPException(status_code=403, detail=BAN_PROTECTED_DETAIL)
    return target


@router.post("/{user_id}/ban")
async def ban_user(user_id: str, body: BanBody | None = None, me: dict = Depends(require_area("club"))):
    db = get_db()
    if user_id == me["id"]:
        raise HTTPException(status_code=400, detail="Das eigene Konto lässt sich nicht bannen.")
    target = await _ban_target(db, user_id, me, banning=True)
    reason = ((body.reason if body else None) or "").strip()
    if len(reason) < BAN_REASON_MIN_LENGTH:
        raise HTTPException(status_code=422, detail=f"Bitte einen Grund angeben (mindestens {BAN_REASON_MIN_LENGTH} Zeichen).")
    if target.get("is_banned"):
        return {"ok": True, "already": True}
    now = now_utc().isoformat()
    await db.users.update_one({"id": user_id}, {"$set": {"is_banned": True, "updated_at": now}})
    await db.audit_logs.insert_one({"id": new_id(), "action": "user.ban", "target_id": user_id,
                                     "actor_id": me["id"], "data": {"reason": reason}, "created_at": now})
    # Die Person erfährt den Grund (#1357) - per Mail, weil sie sich nicht mehr anmelden kann.
    notified = False
    if target.get("email"):
        base = await _frontend_base_url()
        result = await send_template(
            "account_banned", target["email"],
            display_name=target.get("display_name") or target.get("username") or "",
            reason=reason, appeal_url=f"{base}/contact" if base else "",
            dedupe_key=f"account_banned:{user_id}:{now}",
            mail_meta={"kind": "account_banned", "user_id": user_id, "username": target.get("username")},
        )
        notified = bool(result and result.get("ok", True) is not False)
    return {"ok": True, "notified": notified}


@router.post("/{user_id}/unban")
async def unban_user(user_id: str, body: BanBody | None = None, me: dict = Depends(require_area("club"))):
    db = get_db()
    await _ban_target(db, user_id, me)
    note = ((body.reason if body else None) or "").strip()
    now = now_utc().isoformat()
    await db.users.update_one({"id": user_id}, {"$set": {"is_banned": False, "updated_at": now}})
    await db.audit_logs.insert_one({"id": new_id(), "action": "user.unban", "target_id": user_id,
                                     "actor_id": me["id"], "data": {"reason": note} if note else {}, "created_at": now})
    return {"ok": True}


@router.post("/{user_id}/confirm-email")
async def confirm_email_by_hand(user_id: str, body: BanBody | None = None, me: dict = Depends(require_area("club"))):
    """E-Mail von Hand bestätigen (#2880), wenn die Bestätigungsmail nicht ankommt. Nie das eigene Konto, immer mit Grund;
    Konten mit Adminbereich nur durch den Superadmin. Der Zugriff aufs Postfach ist damit nicht bewiesen - das Kennzeichen
    ``email_verified_manually`` hält solche Konten aus der automatischen Dolibarr-Zuordnung heraus."""
    from services.permissions import ban_protected

    if user_id == me["id"]:
        raise HTTPException(status_code=403, detail="Die eigene E-Mail-Adresse bestätigt eine andere Person.")
    db = get_db()
    target = await db.users.find_one({"id": user_id}, {"_id": 0, "id": 1, "role": 1, "areas": 1, "email": 1,
                                                       "email_verified": 1, "is_active": 1, "is_banned": 1})
    if not target:
        raise HTTPException(status_code=404, detail="Nutzer nicht gefunden")
    if me.get("role") != "superadmin" and await ban_protected(target, db):
        raise HTTPException(status_code=403, detail="Bei Konten mit Adminbereich oder Admin-Rolle bestätigt nur der Superadmin die E-Mail-Adresse.")
    reason = ((body.reason if body else None) or "").strip()
    if len(reason) < BAN_REASON_MIN_LENGTH:
        raise HTTPException(status_code=422, detail=f"Bitte einen Grund angeben (mindestens {BAN_REASON_MIN_LENGTH} Zeichen).")
    if target.get("is_banned") or target.get("is_active") is False:
        raise HTTPException(status_code=409, detail="Das Konto ist gesperrt oder deaktiviert.")
    if target.get("email_verified") is not False:
        return {"ok": True, "already": True}
    now = now_utc()
    result = await db.users.update_one(
        {"id": user_id, "email": target.get("email"), "email_verified": False},
        {"$set": {"email_verified": True, "email_verified_manually": True, "email_verified_at": now, "updated_at": now.isoformat()},
         "$unset": {"signup_next": ""}},
    )
    if not result.modified_count:
        return {"ok": True, "already": True}
    # Offene Links aus den Mails sind damit erledigt.
    await db.email_verification_tokens.update_many({"user_id": user_id, "used": False}, {"$set": {"used": True, "used_at": now}})
    await db.audit_logs.insert_one({"id": new_id(), "action": "user.email_confirmed_by_hand", "target_id": user_id,
                                     "actor_id": me["id"], "data": {"reason": reason}, "created_at": now.isoformat()})
    return {"ok": True}


@router.put("/{user_id}/role")
@router.post("/{user_id}/role")
async def set_role(user_id: str, body: RoleUpdate, me: dict = Depends(require_super())):
    from services.permissions import LAST_SUPERADMIN_DETAIL, ROLE_LABELS, usable_superadmins
    from services.rights_notices import areas_snapshot, tell_rights_change

    db = get_db()
    target = await db.users.find_one({"id": user_id}, {"_id": 0, "id": 1, "role": 1})
    if not target:
        raise HTTPException(status_code=404, detail="Nutzer nicht gefunden")
    previous = target.get("role") or "player"
    if previous == body.role:
        return await db.users.find_one({"id": user_id}, private_projection())
    if previous == "superadmin" and not await usable_superadmins(db, without=user_id):
        raise HTTPException(status_code=409, detail=LAST_SUPERADMIN_DETAIL)
    before = await areas_snapshot(db, [user_id])
    await db.users.update_one(
        {"id": user_id},
        {"$set": {"role": body.role, "roles": [body.role], "updated_at": now_utc().isoformat()}},
    )
    # Zwei stufen sich gleichzeitig gegenseitig herab: beide sehen danach keinen mehr und nehmen es zurück.
    if previous == "superadmin" and not await usable_superadmins(db):
        await db.users.update_one({"id": user_id}, {"$set": {"role": previous, "roles": [previous], "updated_at": now_utc().isoformat()}})
        raise HTTPException(status_code=409, detail=LAST_SUPERADMIN_DETAIL)
    await db.audit_logs.insert_one({"id": new_id(), "action": "user.role_change", "target_id": user_id,
                                     "actor_id": me["id"], "data": {"role": body.role, "from": previous},
                                     "created_at": now_utc().isoformat()})
    if user_id != me["id"]:
        after = await areas_snapshot(db, [user_id])
        await tell_rights_change(db, user_id, f"Deine Rolle ist jetzt „{ROLE_LABELS.get(body.role, body.role)}“.",
                                 before.get(user_id, set()), after.get(user_id, set()))
    u = await db.users.find_one({"id": user_id}, private_projection())
    return u


@router.put("/{user_id}/areas")
async def set_areas(user_id: str, body: AreasUpdate, me: dict = Depends(require_super())):
    """Freigaben je Bereich (#287): nur Turnierleitung, Redaktion, Vereinsverwaltung; System bleibt an der Rolle."""
    from services.permissions import GRANTABLE_AREAS, clean_grants
    from services.rights_notices import areas_snapshot, tell_rights_change

    unknown = [a for a in body.areas if a not in GRANTABLE_AREAS]
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unbekannter Bereich: {', '.join(unknown)}. Erlaubt: {', '.join(GRANTABLE_AREAS)}.")
    areas = clean_grants(body.areas)
    db = get_db()
    target = await db.users.find_one({"id": user_id}, {"_id": 0, "id": 1, "areas": 1})
    if not target:
        raise HTTPException(status_code=404, detail="Nutzer nicht gefunden")
    before = await areas_snapshot(db, [user_id])
    await db.users.update_one({"id": user_id}, {"$set": {"areas": areas, "updated_at": now_utc().isoformat()}})
    await db.audit_logs.insert_one({"id": new_id(), "action": "user.areas_change", "target_id": user_id,
                                     "actor_id": me["id"], "data": {"areas": areas, "from": target.get("areas") or []},
                                     "created_at": now_utc().isoformat()})
    if user_id != me["id"]:
        after = await areas_snapshot(db, [user_id])
        await tell_rights_change(db, user_id, "", before.get(user_id, set()), after.get(user_id, set()))
    u = await db.users.find_one({"id": user_id}, private_projection())
    return u


RIGHTS_HISTORY_LIMIT = 100


@router.get("/{user_id}/rights-history")
async def rights_history(user_id: str, me: dict = Depends(require_area("club"))):
    """Rechte-Verlauf einer Person (#2125): Rollen, Freigaben, Vorstandsposten - fürs Blatt unter „Alle Benutzer“, auch ohne
    Bereich System. Nur diese Einträge und nur diese Felder, kein Griff ins ganze Protokoll."""
    db = get_db()
    if not await db.users.find_one({"id": user_id}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="Nutzer nicht gefunden")
    # Ein Posten zeigt auf das Konto oder auf das Mitgliederprofil dahinter.
    refs = [user_id, *[row["id"] async for row in db.club_member_profiles.find({"user_id": user_id}, {"_id": 0, "id": 1})]]
    rows = await db.audit_logs.find({"$or": [
        {"action": {"$in": ["user.role_change", "user.areas_change"]}, "target_id": user_id},
        {"action": "board.assign", "$or": [{"data.from": {"$in": refs}}, {"data.to": {"$in": refs}}]},
        {"action": {"$in": ["board.status", "board.delete"]}, "data.holders": {"$in": refs}},
    ]}, {"_id": 0, "id": 1, "action": 1, "actor_id": 1, "data": 1, "created_at": 1}).sort("created_at", -1).to_list(RIGHTS_HISTORY_LIMIT)
    actors = {row["id"]: row.get("display_name") or row.get("username") async for row in db.users.find(
        {"id": {"$in": sorted({row["actor_id"] for row in rows if row.get("actor_id")})}}, {"_id": 0, "id": 1, "display_name": 1, "username": 1})}
    items = []
    for row in rows:
        data = row.get("data") or {}
        item = {"id": row.get("id"), "action": row.get("action"), "at": row.get("created_at"), "actor": actors.get(row.get("actor_id"))}
        if row["action"] == "user.role_change":
            item.update({"to": data.get("role"), "from": data.get("from")})
        elif row["action"] == "user.areas_change":
            item.update({"to": data.get("areas") or [], "from": data.get("from") or []})
        else:
            item.update({"title": data.get("title") or data.get("position"), "field": data.get("field"), "active": data.get("active"),
                         "joined": data.get("to") in refs if row["action"] == "board.assign" else None})
        items.append(item)
    return {"items": items}


@router.delete("/{user_id}")
async def delete_user(user_id: str, me: dict = Depends(require_super())):
    db = get_db()
    if user_id == me["id"]:
        raise HTTPException(status_code=400, detail="Nutze für dein eigenes Konto die Datenschutzseite.")
    user = await db.users.find_one({"id": user_id}, {"_id": 0, "id": 1, "role": 1})
    if not user:
        raise HTTPException(status_code=404, detail="Nutzer nicht gefunden")
    if user.get("role") == "superadmin":
        raise HTTPException(403, "Andere Superadmins dürfen nicht anonymisiert werden.")
    from routes.dsgvo_routes import _anonymize_user_data
    await _anonymize_user_data(db, user_id, me["id"], "user.admin_anonymize")
    return {"ok": True, "anonymized": True}
