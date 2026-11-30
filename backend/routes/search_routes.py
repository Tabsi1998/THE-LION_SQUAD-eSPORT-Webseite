"""Public global search for quick navigation."""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Query, Request

from auth import get_optional_user
from database import get_db
from services.permissions import is_confirmed_tournament_lead
from models import now_utc
from services.public_phase import derive_public_phase
from services.league_scope import is_league_staffel, league_label
from services.tournament_permissions import leads_tournament
from services.visibility import sees_member_content, user_can_see
from services.visibility import lead_can_see
from services import faq_protected, news_channels, site_pages
from services.news_categories import category_label
from services.query_filters import safe_regex
from services.usernames import profile_path

router = APIRouter(prefix="/api/search", tags=["search"])
# Entwürfe und nicht öffentliche Turniere findet nur, wer sie auch verwaltet - mit bestätigter Zwei-Faktor-Anmeldung
# (#291, #1469). News-Entwürfe findet niemand über die Suche (#2122 NW2).


def _parse_dt(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed
    except ValueError:
        return None


def _published_now(post: dict) -> bool:
    published_at = _parse_dt(post.get("published_at"))
    return not published_at or published_at <= now_utc()


def _result(kind: str, title: str, url: str, **extra) -> dict:
    return {
        "kind": kind,
        "title": title,
        "url": url,
        **{key: value for key, value in extra.items() if value not in (None, "", [])},
    }


async def _search_tournaments(db, pattern: str, user: dict | None, limit: int) -> list[dict]:
    query = {
        "$or": [
            {"title": {"$regex": pattern, "$options": "i"}},
            {"description": {"$regex": pattern, "$options": "i"}},
        ],
    }
    rows = await db.tournaments.find(
        query,
        {"_id": 0, "id": 1, "title": 1, "slug": 1, "description": 1, "status": 1, "visibility": 1, "is_public": 1, "start_date": 1, "banner_url": 1,
         "league_context": 1},
    ).sort("created_at", -1).to_list(limit * 3)
    out = []
    is_staff = is_confirmed_tournament_lead(user)
    for row in rows:
        # Staffeln (#2203): die Turnierleitung sieht sie wie alle anderen, Liga-Rechte wie sonst die Leitung.
        staffel = is_league_staffel(row)
        leads = await leads_tournament(user, row.get("id")) if staffel else is_staff
        if not leads and (row.get("status") == "draft" or row.get("is_public") is False):
            continue
        if not leads and staffel and not await user_can_see(user, row.get("visibility") or "public"):
            continue
        if not staffel and not await lead_can_see(user, row.get("visibility") or "public"):
            continue
        phase = derive_public_phase(row, "tournament")
        status_label = phase.get("label") or row.get("status")
        # Liga (docs/LIGA.md): eine Staffel gekennzeichnet - „Liga · Staffel A · Läuft“.
        label = league_label(row)
        out.append(_result(
            "tournament",
            row.get("title") or "Turnier",
            f"/tournaments/{row.get('slug') or row.get('id')}",
            subtitle=" · ".join(part for part in (label, status_label) if part) or None,
            date=row.get("start_date"),
            image=row.get("banner_url"),
        ))
        if len(out) >= limit:
            break
    return out


async def _search_events(db, pattern: str, user: dict | None, limit: int) -> list[dict]:
    rows = await db.events.find(
        {
            "$or": [
                {"name": {"$regex": pattern, "$options": "i"}},
                {"description": {"$regex": pattern, "$options": "i"}},
                {"location": {"$regex": pattern, "$options": "i"}},
            ],
        },
        {"_id": 0, "id": 1, "name": 1, "slug": 1, "description": 1, "status": 1, "visibility": 1, "start_date": 1, "banner_url": 1},
    ).sort("start_date", -1).to_list(limit * 3)
    out = []
    is_staff = is_confirmed_tournament_lead(user)
    for row in rows:
        if row.get("status") == "draft" and not is_staff:
            continue
        if not await lead_can_see(user, row.get("visibility") or "public"):
            continue
        phase = derive_public_phase(row, "event")
        out.append(_result(
            "event",
            row.get("name") or "Event",
            f"/events/{row.get('slug') or row.get('id')}",
            subtitle=phase.get("label") or row.get("status"),
            date=row.get("start_date"),
            image=row.get("banner_url"),
        ))
        if len(out) >= limit:
            break
    return out


async def _search_news(db, pattern: str, user: dict | None, limit: int, channel: str = "web") -> list[dict]:
    rows = await db.news_posts.find(
        {
            "$or": [
                {"title": {"$regex": pattern, "$options": "i"}},
                {"excerpt": {"$regex": pattern, "$options": "i"}},
                {"content": {"$regex": pattern, "$options": "i"}},
                {"category": {"$regex": pattern, "$options": "i"}},
            ],
        },
        {"_id": 0, "id": 1, "title": 1, "slug": 1, "excerpt": 1, "published": 1, "published_at": 1, "created_at": 1, "visibility": 1, "banner_url": 1, "category": 1,
         "channels": 1},
    ).sort([("published_at", -1), ("created_at", -1)]).to_list(limit * 3)
    out = []
    # Website und App teilen sich die Suche (#1532): jede findet nur ihre News.
    for row in news_channels.filter_channel(rows, channel):
        # Die Suche ist eine öffentliche Liste (#2122 NW2): Entwürfe und geplante Beiträge findet auch das Admin-Team
        # hier nicht - die stehen in Admin → News.
        if row.get("published") is False or not _published_now(row):
            continue
        if not await user_can_see(user, row.get("visibility") or "public"):
            continue
        out.append(_result(
            "news",
            row.get("title") or "News",
            f"/news/{row.get('slug') or row.get('id')}",
            # Deutscher Name statt Rohwert (#1237): „Ankündigung“, nicht „announcement“ - auch für die App.
            subtitle=category_label(row.get("category")) or None,
            date=row.get("published_at") or row.get("created_at"),
            image=row.get("banner_url"),
        ))
        if len(out) >= limit:
            break
    return out


async def _search_players(db, pattern: str, limit: int) -> list[dict]:
    rows = await db.users.find(
        {
            "privacy_public_profile": True,
            "is_active": True,
            "is_banned": {"$ne": True},
            "$or": [
                {"username": {"$regex": pattern, "$options": "i"}},
                {"display_name": {"$regex": pattern, "$options": "i"}},
            ],
        },
        {"_id": 0, "id": 1, "username": 1, "display_name": 1, "avatar_url": 1, "favorite_games": 1},
    ).sort("username", 1).to_list(limit)
    return [
        _result(
            "player",
            row.get("display_name") or row.get("username") or "Spieler",
            profile_path(row["username"]),
            subtitle=row.get("username"),
            image=row.get("avatar_url"),
        )
        for row in rows
        if row.get("username")
    ]


async def _search_teams(db, pattern: str, limit: int) -> list[dict]:
    rows = await db.teams.find(
        {
            "is_public": {"$ne": False},
            "$or": [
                {"name": {"$regex": pattern, "$options": "i"}},
                {"tag": {"$regex": pattern, "$options": "i"}},
                {"description": {"$regex": pattern, "$options": "i"}},
            ],
        },
        {"_id": 0, "id": 1, "name": 1, "tag": 1, "logo_url": 1, "member_ids": 1},
    ).sort("created_at", -1).to_list(limit)
    return [
        _result(
            "team",
            row.get("name") or row.get("tag") or "Team",
            f"/teams/{row.get('id')}",
            subtitle=row.get("tag"),
            image=row.get("logo_url"),
            count=len(row.get("member_ids") or []),
        )
        for row in rows
        if row.get("id")
    ]


async def _search_league_rules(db, pattern: str, user: dict | None, limit: int) -> list[dict]:
    """Regelwerke (#1646): nur gültige Fassungen, nur was die Person als Seite sehen darf."""
    from services.league_rules import search_results

    return [_result("league_rules", row["title"], row["url"], subtitle=row["subtitle"], date=row["date"])
            for row in await search_results(db, pattern, user, limit)]


def _search_pages(needle: str, access: dict, limit: int) -> list[dict]:
    """Seiten (#1237): feste Liste in services/site_pages.py, nur was die Person öffnen darf."""
    return [_result("page", page["title"], page["url"], subtitle=page["subtitle"])
            for page in site_pages.search_pages(needle, access, limit)]


MAX_PAGES = 5
MAX_ANSWERS = 3
# Stufen, für die viewer_access weitere Abfragen braucht (Helfer-Einsätze, Liga-Leitung, Bereich Turnierleitung).
_STAFF_LEVELS = {"helfer", "turnierleitung", "turnierleitung_verwaltung"}


def _search_answers(needle: str, access: dict, limit: int) -> list[dict]:
    """Geschützte FAQ-Antworten (#1237) mit denselben Rechten wie ``GET /api/faq``. Die öffentlichen Antworten sucht die
    Website selbst in ihrer fragen.json - Gäste bekommen hier nie etwas."""
    questions = faq_protected.visible_questions(access)
    return [_result("faq", row["frage"], f"/faq#frage-{row['id']}", subtitle=row["antwort"], id=row["id"])
            for row in site_pages.search_answers(needle, questions, limit)]


async def _viewer_access(user: dict | None, needle: str) -> dict:
    """Rechte wie in der FAQ (#2448). Helfer- und Leitungs-Stufen kosten weitere Abfragen - die laufen nur, wenn eine
    geschützte Frage dieser Stufen zur Suche passt; sonst reichen Anmeldung und Mitgliedschaft."""
    if not user:
        return dict(faq_protected.NO_ACCESS)
    candidates = site_pages.search_answers(needle, list(faq_protected.PROTECTED_QUESTIONS), len(faq_protected.PROTECTED_QUESTIONS))
    if any(row["sichtbar_fuer"] in _STAFF_LEVELS for row in candidates):
        return await faq_protected.viewer_access(user)
    return {**faq_protected.NO_ACCESS, "angemeldet": True, "mitglied": await sees_member_content(user)}


@router.get("")
async def global_search(
    request: Request,
    q: str = Query(default="", min_length=0, max_length=80),
    limit: int = Query(default=6, ge=1, le=12),
    pages: bool = Query(default=False),
    user: dict | None = Depends(get_optional_user),
):
    needle = (q or "").strip()
    if len(needle) < 2:
        return {"q": needle, "items": []}
    db = get_db()
    pattern = safe_regex(needle)
    channel = news_channels.request_channel(request)
    access = await _viewer_access(user, needle)
    # Seiten (#1237) führen auf Adressen der Website. Die App bekommt sie erst, wenn sie danach fragt (``pages=1``) -
    # ältere App-Versionen könnten /contact oder /membership/join nicht öffnen. Antworten (/faq#frage-…) kann sie.
    page_hits = _search_pages(needle, access, min(limit, MAX_PAGES)) if channel == "web" or pages else []
    groups = [
        await _search_tournaments(db, pattern, user, limit),
        await _search_events(db, pattern, user, limit),
        await _search_news(db, pattern, user, limit, channel),
        await _search_players(db, pattern, limit),
        await _search_teams(db, pattern, limit),
        await _search_league_rules(db, pattern, user, limit),
    ]
    others = [item for group in groups for item in group]
    # Gekürzt wird je Gruppe: viele Turniere oder News drängen Seiten und Antworten nicht hinaus. Seiten stehen zuerst.
    return {"q": needle, "items": page_hits + others[: limit * 5] + _search_answers(needle, access, MAX_ANSWERS)}
