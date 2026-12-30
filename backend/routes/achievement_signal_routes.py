"""Kleine Ereignisse für die Erfolge (#616): Signale vom Client, GG-Lob nach dem Match, Gelesen-Marker für
News, Zuschauer-Ping für Streams. Alles nur mit Anmeldung, alles gedeckelt, nichts davon zeigt anderen,
wer was getan hat - die Zähler sind das Einzige, was nach außen geht.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from auth import get_current_user, get_optional_user
from database import get_db
from models import new_id, now_utc
from services.permissions import is_confirmed_admin_role
from services import achievement_counters as counters
from services.log_safe import log_safe
from services.rate_limit import enforce_rate_limit

router = APIRouter(tags=["achievement-signals"])
logger = logging.getLogger("tls.achievements.signals")


class SignalBody(BaseModel):
    name: str = Field(min_length=2, max_length=40)
    count: int = Field(1, ge=1, le=200)
    # Nachmelden (#678): der Tag, an dem gesammelt wurde - ohne Angabe heute.
    day: str | None = Field(None, max_length=10)


class SignalBatch(BaseModel):
    items: list[SignalBody] = Field(min_length=1, max_length=40)


@router.post("/api/achievements/signal")
async def post_signal(body: SignalBody, request: Request, me: dict = Depends(get_current_user)):
    """Ein Signal melden (Kürbis, Konami, Schneeflocken …). Unbekannte Namen sind ein Fehler, Deckel und
    Saison entscheidet der Server."""
    await enforce_rate_limit(request, "achievement_signal", 30, 60, subject=me["id"])
    if counters.signal_name(body.name) not in counters.SIGNAL_RULES:
        raise HTTPException(400, "Dieses Signal gibt es nicht.")
    result = await counters.record_signal(me["id"], body.name, body.count, body.day)
    if result.get("accepted"):
        from services.achievement_queue import request_evaluation
        await request_evaluation([me["id"]], f"signal:{body.name}", sources={"signal"})
    return result


@router.post("/api/achievements/signals")
async def post_signals(body: SignalBatch, request: Request, me: dict = Depends(get_current_user)):
    """Mehrere Signale auf einmal (#678): was der Client gesammelt hat, seit er zuletzt melden konnte - auch von den
    Tagen davor. Jede Zeile bekommt ihre eigene Antwort; eine unbekannte oder abgelehnte Zeile hält die anderen nicht
    auf. Danach wird sofort ausgewertet - nur die Zähler aus Signalen, damit die neue Stufe gleich gefeiert werden
    kann (``newly_awarded``). Geht das schief, holt es die Warteschlange nach."""
    await enforce_rate_limit(request, "achievement_signal_batch", 12, 60, subject=me["id"])
    results = []
    for item in body.items:
        outcome = await counters.record_signal(me["id"], item.name, item.count, item.day)
        results.append({"name": item.name, "day": outcome.get("day") or item.day, **{k: v for k, v in outcome.items() if k != "day"}})
    accepted = sorted({row["name"] for row in results if row.get("accepted")})
    newly = 0
    if accepted:
        try:
            from badges import evaluate_user_progress
            from services.achievement_core import loud_awards
            # Nur laut Vergebenes zählt (#2340): Die Seite feiert die neuesten ``newly_awarded`` Stufen - still
            # nachgerechnete (Neuberechnung) kämen sonst als längst gesehene noch einmal.
            with loud_awards() as loud:
                await evaluate_user_progress(me["id"], {"signal"}, legacy=False)
            newly = len(loud)
        except Exception:  # noqa: BLE001 - die Zählung steht; ausgewertet wird dann über die Warteschlange
            logger.warning("[achievements] signal evaluation failed for %s", log_safe(me["id"]), exc_info=True)
            from services.achievement_queue import request_evaluation
            await request_evaluation([me["id"]], f"signals:{','.join(accepted)}"[:120], sources={"signal"})
    return {"results": results, "accepted": sum(1 for row in results if row.get("accepted")), "newly_awarded": newly}


@router.get("/api/achievements/collectibles")
async def my_collectibles(me: dict = Depends(get_current_user)):
    """Die eigenen Saison-Fundstücke (#678): je Saison, was gesammelt wurde - insgesamt, in dieser Saison, heute.
    Persönlich, deshalb nur für die Person selbst."""
    from routes.seasons_routes import load_context
    from services import collectibles
    db = get_db()
    stored, founded = await load_context(db)
    return await collectibles.overview(db, me["id"], stored, founded)


# Wer fremde Fundstücke immer sieht - dieselben Rollen wie bei den Erfolgen (badge_routes.py), mit bestätigter
# Zwei-Faktor-Anmeldung (#1469).
STAFF_ROLES = {"tournament_admin", "club_admin", "superadmin"}


@router.get("/api/achievements/collectibles/user/{user_id}")
async def public_collectibles(user_id: str, viewer: dict | None = Depends(get_optional_user)):
    """Die Saison-Fundstücke einer anderen Person (#678): nur mit öffentlichem Profil UND dem eigenen Schalter
    „Saison-Fundstücke öffentlich“ (Vorgabe aus) - und dann nur die Summen. Die Person selbst und das Admin-Team sehen
    sie immer (ebenfalls nur die Summen, wie andere sie sehen würden)."""
    from routes.seasons_routes import load_context
    from services import collectibles
    db = get_db()
    user = await db.users.find_one({"id": user_id}, {"_id": 0, "id": 1, "privacy_public_profile": 1, "privacy_season_finds_public": 1})
    if not user:
        raise HTTPException(404, "Nutzer nicht gefunden.")
    viewer_is_owner = bool(viewer and viewer.get("id") == user_id)
    viewer_is_staff = is_confirmed_admin_role(viewer, STAFF_ROLES)
    if not user.get("privacy_public_profile") and not (viewer_is_owner or viewer_is_staff):
        raise HTTPException(404, "Nutzer nicht gefunden.")
    if user.get("privacy_season_finds_public") is not True and not (viewer_is_owner or viewer_is_staff):
        return {"hidden": True, "total": 0, "seasons": []}
    stored, founded = await load_context(db)
    view = collectibles.public_view(await collectibles.overview(db, user_id, stored, founded))
    return {**view, "hidden": False, "public": user.get("privacy_season_finds_public") is True}


# ------------------------------------------------------------------ GG-Lob

async def _sides(db, match: dict) -> dict[str, set[str]]:
    """registration_id → Personen dahinter (direkt oder als Teammitglied)."""
    ids = [slot.get("registration_id") for slot in match.get("slots") or [] if slot.get("registration_id")]
    regs = await db.tournament_registrations.find({"id": {"$in": ids}}, {"_id": 0, "id": 1, "user_id": 1, "team_id": 1}).to_list(50)
    team_ids = [r["team_id"] for r in regs if r.get("team_id")]
    teams = {t["id"]: t async for t in db.teams.find({"id": {"$in": team_ids}}, {"_id": 0, "id": 1, "member_ids": 1})} if team_ids else {}
    out: dict[str, set[str]] = {}
    for reg in regs:
        people = set()
        if reg.get("user_id"):
            people.add(reg["user_id"])
        if reg.get("team_id"):
            people |= set((teams.get(reg["team_id"]) or {}).get("member_ids") or [])
        out[reg["id"]] = people
    return out


async def _commend_state(db, match_id: str, user_id: str) -> dict:
    match = await db.matches_v2.find_one({"id": match_id}, {"_id": 0, "id": 1, "status": 1, "slots": 1})
    if not match:
        raise HTTPException(404, "Match nicht gefunden.")
    sides = await _sides(db, match)
    mine = [reg_id for reg_id, people in sides.items() if user_id in people]
    others = [reg_id for reg_id in sides if reg_id not in mine]
    given = await db.match_commendations.find_one({"match_id": match_id, "from_registration_id": {"$in": mine}}, {"_id": 0}) if mine else None
    received = await db.match_commendations.count_documents({"match_id": match_id, "to_registration_id": {"$in": mine}}) if mine else 0
    return {
        "match": match, "mine": mine, "others": others,
        "state": {"participant": bool(mine), "completed": match.get("status") == "completed", "can_commend": bool(mine) and len(others) == 1 and match.get("status") == "completed" and given is None,
                  "given": given is not None, "received": received},
    }


@router.get("/api/matches/{match_id}/commend")
async def get_commend(match_id: str, me: dict = Depends(get_current_user)):
    return (await _commend_state(get_db(), match_id, me["id"]))["state"]


@router.post("/api/matches/{match_id}/commend")
async def post_commend(match_id: str, me: dict = Depends(get_current_user)):
    """GG: eine Seite lobt die andere - einmal je Match und Seite, nur nach dem Ende, nur Beteiligte."""
    db = get_db()
    info = await _commend_state(db, match_id, me["id"])
    if not info["state"]["participant"]:
        raise HTTPException(403, "Nur wer mitgespielt hat, kann GG geben.")
    if not info["state"]["completed"]:
        raise HTTPException(400, "GG gibt es erst nach dem Match.")
    if info["state"]["given"]:
        return {**info["state"], "already": True}
    if len(info["others"]) != 1:
        raise HTTPException(400, "Für dieses Match gibt es keinen Gegner zum Loben.")
    doc = {"id": new_id(), "match_id": match_id, "from_registration_id": info["mine"][0], "to_registration_id": info["others"][0], "from_user_id": me["id"], "created_at": now_utc().isoformat()}
    await db.match_commendations.insert_one(doc)
    sides = await _sides(db, info["match"])
    from services.achievement_queue import request_evaluation
    await request_evaluation([me["id"], *sides.get(info["others"][0], set())], "commend", sources={"match"})
    state = (await _commend_state(db, match_id, me["id"]))["state"]
    return {**state, "already": False}


# ------------------------------------------------------------------ Gelesen und gesehen

@router.post("/api/news/{slug}/read")
async def mark_news_read(slug: str, request: Request, me: dict = Depends(get_current_user)):
    """Ein Aufruf mit Anmeldung zählt als gelesen - nur die Zahl, keine Liste in der API. Gezählt wird, was die
    Person auf der Seite auch lesen kann: veröffentlicht, Zeitpunkt erreicht, für sie sichtbar - und auf der Website
    keine News „nur App“ (#2553): dort steht statt des Inhalts nur der Hinweis auf die App. Die App öffnet per Link jede
    News (``services/news_channels.py``), dort zählt also auch „nur Website“."""
    from routes.news_routes import _published_now
    from services import news_channels
    from services.slug_utils import find_by_slug_or_history
    from services.visibility import user_can_see

    db = get_db()
    post, _moved = await find_by_slug_or_history(
        db.news_posts, slug, {"_id": 0, "id": 1, "published": 1, "published_at": 1, "visibility": 1, "channels": 1})
    readable = (bool(post) and post.get("published") is not False and _published_now(post)
                and (news_channels.request_channel(request) != "web" or news_channels.in_channel(post, "web"))
                and await user_can_see(me, post.get("visibility") or "public"))
    if not readable:
        raise HTTPException(404, "Beitrag nicht gefunden.")
    result = await db.news_reads.update_one({"user_id": me["id"], "news_id": post["id"]}, {"$setOnInsert": {"user_id": me["id"], "news_id": post["id"], "read_at": now_utc().isoformat()}}, upsert=True)
    if result.upserted_id is not None:
        from services.achievement_queue import request_evaluation
        await request_evaluation([me["id"]], "news_read", sources={"community"})
    return {"read": True, "total": await db.news_reads.count_documents({"user_id": me["id"]})}


# Zuschauer-Ping: Plattform und Kanal (oder Video), so wie die Seite den Player einbettet.
WATCH_PLATFORMS = ("twitch", "youtube", "kick")
WATCH_NAME_CHARS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789_.@-")
# So viele verschiedene Streams zählen je Tag - wer mehr offen hat, schaut nicht mehr zu.
WATCHES_PER_DAY = 12


def watch_key(value: str) -> str:
    """``Twitch:The_Lion_Squad`` → ``twitch:the_lion_squad`` - leer, wenn es keine Kennung eines Streams ist."""
    platform, _, name = str(value or "").strip().lower().partition(":")
    fits = platform in WATCH_PLATFORMS and 2 <= len(name) <= 64 and set(name) <= WATCH_NAME_CHARS
    return f"{platform}:{name}" if fits else ""


class WatchBody(BaseModel):
    key: str = Field(min_length=2, max_length=120)


@router.post("/api/streams/watch")
async def stream_watched(body: WatchBody, request: Request, me: dict = Depends(get_current_user)):
    """Zuschauer-Ping: ein eingebetteter Stream war eine Minute offen - eins je Stream und Tag, höchstens
    ``WATCHES_PER_DAY`` am Tag."""
    await enforce_rate_limit(request, "stream_watch", 20, 60, subject=me["id"])
    key = watch_key(body.key)
    if not key:
        raise HTTPException(400, "Diesen Stream gibt es nicht.")
    db = get_db()
    day = now_utc().astimezone(counters.VIENNA).date().isoformat()
    known = await db.stream_watches.find_one({"user_id": me["id"], "key": key, "day": day}, {"_id": 0, "key": 1})
    if not known and await db.stream_watches.count_documents({"user_id": me["id"], "day": day}) >= WATCHES_PER_DAY:
        return {"watched": False, "reason": "cap", "total": await db.stream_watches.count_documents({"user_id": me["id"]})}
    result = await db.stream_watches.update_one({"user_id": me["id"], "key": key, "day": day}, {"$setOnInsert": {"user_id": me["id"], "key": key, "day": day, "at": now_utc().isoformat()}}, upsert=True)
    if result.upserted_id is not None:
        from services.achievement_queue import request_evaluation
        await request_evaluation([me["id"]], "stream_watch", sources={"stream"})
    return {"watched": True, "total": await db.stream_watches.count_documents({"user_id": me["id"]})}
