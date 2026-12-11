"""News-Entwurf auf Knopfdruck (#1668): aus einem abgeschlossenen Turnier, einer Fast Lap oder einer Serie.

- ``GET /api/admin/news-drafts/{kind}/{id}``: gibt es schon einen Entwurf? ``state``: ``none``, ``draft`` (unverändert
  aus den Daten), ``edited`` (von Hand bearbeitet) oder ``published`` (veröffentlicht bzw. schon draußen gewesen).
- ``POST /api/admin/news-drafts`` mit ``{kind, id, awards?}``: legt den Entwurf an oder frischt ihn aus den Daten auf.
  ``awards``: eigene Auszeichnungen (Titel und Name, freie Zeilen) - sie stehen im Abschnitt „Auszeichnungen“ und bleiben
  am Entwurf gemerkt (``report_awards``); ein Name, der in der Serie ein Vereinsprofil hat, wird verlinkt.

Regeln:

- Nur ein Entwurf je Quelle (eindeutiger Index auf ``report_source``). Ein zweiter Klick öffnet den vorhandenen: Ist er
  noch so, wie er erzeugt wurde, kommen die neuen Daten hinein (``updated``/``unchanged``); hat die Redaktion ihn
  bearbeitet (``edited``) oder ging er schon hinaus (``published``), bleibt er, wie er ist - nichts geht verloren.
- Es entsteht immer nur ein **Entwurf**: ``published`` ist ``False``, kein Newsletter, kein Discord, keine Meldung.
  Veröffentlicht wird im Editor.
- Recht: Bereich ``content`` (Redaktion) - wie jede News. Die Sichtbarkeit des Entwurfs ist nie offener als die der
  Quelle. Was im Text steht, bestimmt ``services/news_report_sources.py`` (nur öffentlich sichtbare Namen).
"""
from __future__ import annotations

import hashlib
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from auth import require_area
from database import get_db
from models import new_id, now_utc
from routes.news_routes import _audit_news, _ever_public
from routes.reference_series_public_routes import public_series
from services import news_channels, news_report_sources, news_report_text
from services.club_name import CLUB_NAME
from services.slug_utils import unique_slug

router = APIRouter(prefix="/api/admin/news-drafts", tags=["news"])

ReportKind = Literal["tournament", "fastlap", "series"]
# Was die Daten schreiben - nur daran erkennt der Server, ob die Redaktion den Entwurf bearbeitet hat.
GENERATED_FIELDS = ("title", "excerpt", "content", "banner_url")


class ReportAward(BaseModel):
    """Eine von Hand ergänzte Auszeichnung (#1668), etwa „Driver of the Season“ - Titel und (optional) Name."""
    title: str = Field(min_length=1, max_length=80)
    name: str = Field(default="", max_length=80)


class ReportRequest(BaseModel):
    kind: ReportKind
    id: str = Field(min_length=1, max_length=80)
    # ``None``: die gemerkten Auszeichnungen des Entwurfs bleiben; eine Liste (auch leer) ersetzt sie.
    awards: list[ReportAward] | None = Field(default=None, max_length=10)


def source_key(kind: str, source_id: str) -> str:
    return f"{kind}:{source_id}"


def fingerprint(doc: dict) -> str:
    # ``report_awards`` zählt nicht: die Auszeichnungen stehen ohnehin im Text (``content``).
    raw = "\x1f".join(str(doc.get(field) or "") for field in GENERATED_FIELDS)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def state_of(post: dict | None) -> str:
    if not post:
        return "none"
    if post.get("published") or _ever_public(post):
        return "published"
    if post.get("report_fingerprint") != fingerprint(post):
        return "edited"
    return "draft"


async def _club_name(db) -> str:
    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0, "club_name": 1}) or {}
    return str(branding.get("club_name") or "").strip() or CLUB_NAME


async def _facts(db, kind: str, source_id: str, me: dict) -> dict:
    try:
        if kind == "tournament":
            facts = await news_report_sources.tournament_facts(db, source_id)
        elif kind == "fastlap":
            facts = await news_report_sources.fastlap_facts(db, source_id)
        else:
            async def load_page(lineage_slug: str, season_slug: str) -> dict:
                return await public_series(lineage_slug, season_slug, me)

            facts = await news_report_sources.series_facts(db, source_id, load_page)
    except news_report_sources.ReportUnavailable as exc:
        raise HTTPException(exc.status, exc.message) from None
    facts["club_name"] = await _club_name(db)
    return facts


def _generated(facts: dict) -> dict:
    texts = news_report_text.render(facts)
    out = {**texts, "banner_url": facts.get("banner_url") or None}
    out["report_fingerprint"] = fingerprint(out)
    return out


def _answer(post: dict, state: str) -> dict:
    return {"news_id": post["id"], "slug": post.get("slug"), "state": state, "awards": post.get("report_awards") or []}


def _clean_awards(awards) -> list[dict]:
    out = []
    for item in awards or []:
        title = " ".join(str(item.get("title") or "").split())
        if title:
            out.append({"title": title, "name": " ".join(str(item.get("name") or "").split())})
    return out


@router.get("/{kind}/{source_id}")
async def report_draft_state(kind: ReportKind, source_id: str, me: dict = Depends(require_area("content"))):
    post = await get_db().news_posts.find_one({"report_source": source_key(kind, source_id)}, {"_id": 0})
    if not post:
        return {"news_id": None, "slug": None, "state": "none", "awards": []}
    return _answer(post, state_of(post))


@router.post("")
async def create_report_draft(body: ReportRequest, me: dict = Depends(require_area("content"))):
    db = get_db()
    key = source_key(body.kind, body.id)
    existing = await db.news_posts.find_one({"report_source": key}, {"_id": 0})
    state = state_of(existing)
    if state in ("published", "edited"):
        return _answer(existing, state)

    facts = await _facts(db, body.kind, body.id, me)
    awards = _clean_awards([item.model_dump() for item in body.awards] if body.awards is not None
                           else (existing or {}).get("report_awards"))
    names = facts.get("names") or {}
    facts["awards"] = [{**item, "href": names.get(item["name"])} for item in awards]
    generated = _generated(facts)
    generated["report_awards"] = awards
    now = now_utc().isoformat()
    actor = me.get("display_name") or me.get("username")

    if existing:
        # Die Quelle kann inzwischen strenger sichtbar sein (z. B. auf „Mitglieder“ gestellt) - der Entwurf folgt, nie
        # wird er offener als zuvor.
        visibility = news_report_sources.stricter(existing.get("visibility"), facts.get("visibility"))
        if existing.get("report_fingerprint") == generated["report_fingerprint"] and existing.get("visibility") == visibility:
            return _answer(existing, "unchanged")
        update = {**generated, "visibility": visibility, "updated_at": now, "updated_by": me["id"], "updated_by_name": actor}
        result = await db.news_posts.update_one(
            # Nur, wenn er in der Zwischenzeit niemand bearbeitet oder veröffentlicht hat.
            {"id": existing["id"], "report_fingerprint": existing.get("report_fingerprint"), "published": {"$ne": True}},
            {"$set": update})
        if not result.modified_count:
            fresh = await db.news_posts.find_one({"id": existing["id"]}, {"_id": 0}) or existing
            return _answer(fresh, state_of(fresh))
        await _audit_news(db, me, "news.update", existing["id"], {"fields": ["Aus den Daten aufgefrischt"]})
        return _answer({**existing, **update}, "updated")

    doc = {
        **generated,
        "id": new_id(),
        "slug": await unique_slug(db.news_posts, generated["title"], fallback="news"),
        "video_url": None,
        "category": "recap",
        "visibility": news_report_sources.stricter(facts.get("visibility")),
        "channels": list(news_channels.DEFAULT_CHANNELS),
        # Nur ein Entwurf - veröffentlicht wird im Editor.
        "published": False,
        "published_at": None,
        "discord_skip": False,
        "share_preview": False,
        "pinned": False,
        "linked_event_ids": [], "linked_tournament_ids": [], "linked_f1_challenge_ids": [], "linked_team_ids": [],
        **(facts.get("links") or {}),
        "mentioned_user_ids": [],
        "report_source": key,
        "created_at": now, "updated_at": now,
        "author_id": me["id"], "author_name": actor, "updated_by": me["id"], "updated_by_name": actor,
    }
    try:
        await db.news_posts.insert_one(dict(doc))
    except DuplicateKeyError:
        # Zwei Klicks zugleich: der andere war schneller - seinen Entwurf öffnen.
        other = await db.news_posts.find_one({"report_source": key}, {"_id": 0})
        if not other:
            raise
        return _answer(other, state_of(other))
    await _audit_news(db, me, "news.create", doc["id"], {"published": False, "report_source": key})
    return _answer(doc, "created")
