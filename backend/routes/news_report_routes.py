"""News-Entwurf auf Knopfdruck (#1668): aus einem abgeschlossenen Turnier, einer Fast Lap oder einer Serie.

- ``GET /api/admin/news-drafts/{kind}/{id}``: gibt es schon einen Entwurf? ``state``: ``none``, ``draft`` (unverändert
  aus den Daten), ``edited`` (von Hand bearbeitet) oder ``published`` (veröffentlicht bzw. schon draußen gewesen).
- ``GET /api/admin/news-drafts/series/{id}/originals``: die öffentlichen Bilder des Veranstalters zum Auswählen.
- ``POST /api/admin/news-drafts`` mit ``{kind, id, awards?, originals?}``: legt den Entwurf an oder frischt ihn aus den Daten auf.
  ``awards``: eigene Auszeichnungen (Titel und Name, freie Zeilen) - sie stehen im Abschnitt „Auszeichnungen“ und bleiben
  am Entwurf gemerkt (``report_awards``); ein Name, der in der Serie ein Vereinsprofil hat, wird verlinkt.
  Dazu (Schritt 2) die Grafiken Podest, „Im Blick“ und Tabelle (``services/news_report_images.py``, als Uploads) und die
  ausgewählten Bilder des Veranstalters (``originals``, als eigene Uploads kopiert).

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
import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from auth import require_area
from database import get_db
from models import new_id, now_utc
from routes.news_routes import _audit_news, _ever_public, _mentioned_user_ids_from_content
from routes.reference_series_public_routes import public_series
from services import news_channels, news_report_images, news_report_sources, news_report_text
from services.club_name import CLUB_NAME
from services.log_safe import log_safe
from services.slug_utils import unique_slug

logger = logging.getLogger("tls.news.report")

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
    # Bilder des Veranstalters (Schritt 2, nur Serie): Kennungen aus ``GET …/series/{id}/originals``. ``None``: die
    # gemerkte Auswahl bleibt; eine Liste (auch leer) ersetzt sie.
    originals: list[str] | None = Field(default=None, max_length=12)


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
    return {"news_id": post["id"], "slug": post.get("slug"), "state": state, "awards": post.get("report_awards") or [],
            "originals": [item["id"] for item in post.get("report_originals") or []]}


async def _with_graphics(db, facts: dict, existing: dict | None, me: dict) -> dict:
    """Schritt 2: Podest, Karte des besten Mitglieds und Tabelle zeichnen und ablegen - ein unverändertes Bild behält
    seine Adresse (``report_images``). Ohne eigenes Titelbild (Serie: nur Logo) wird das Podest zum Titelbild."""
    try:
        drawings = await news_report_images.draw_all(facts)
        stored = await news_report_images.store_all(db, drawings, (existing or {}).get("report_images"), owner=me,
                                                    slug=f"{facts['kind']}-{str(facts['source_id'])[:8]}")
    except (HTTPException, OSError) as exc:
        # Ohne Grafiken ist der Entwurf trotzdem brauchbar - der Text kommt, die Bilder fehlen (Speicher nicht beschreibbar).
        logger.warning("[news-report] graphics skipped for %s: %s", log_safe(facts.get("source_id")), exc)
        facts["images"] = {}
        return (existing or {}).get("report_images") or {}
    facts["images"] = {key: item["url"] for key, item in stored.items()}
    if stored.get("podium") and (facts["kind"] == "series" or not facts.get("banner_url")):
        facts["banner_url"] = stored["podium"]["url"]
    return stored


async def _with_originals(db, facts: dict, wanted, existing: dict | None, me: dict) -> list[dict]:
    """Die ausgewählten Bilder des Veranstalters als eigene Uploads - nur, was die Serienseite öffentlich zeigt; schon
    übernommene behalten ihre Adresse (``report_originals``)."""
    known = {item["id"]: item for item in (existing or {}).get("report_originals") or []}
    ids = list(dict.fromkeys(wanted if wanted is not None else known))
    if facts["kind"] != "series" or not ids:
        facts["originals"] = []
        return []
    public = {item["id"]: item for item in await news_report_sources.series_originals(db, facts["source_id"])}
    out = []
    for image_id in ids:
        if image_id not in public:
            continue
        url = (known.get(image_id) or {}).get("url") or await news_report_images.copy_original(
            db, facts["source_id"], image_id, owner=me)
        if url:
            out.append({"id": image_id, "url": url, "caption": public[image_id]["caption"]})
    facts["originals"] = out
    return out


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
        return {"news_id": None, "slug": None, "state": "none", "awards": [], "originals": []}
    return _answer(post, state_of(post))


@router.get("/series/{series_id}/originals")
async def report_series_originals(series_id: str, me: dict = Depends(require_area("content"))):
    """Bilder des Veranstalters zum Auswählen (Schritt 2): nur die, die die Serienseite öffentlich zeigt."""
    try:
        return {"items": await news_report_sources.series_originals(get_db(), series_id)}
    except news_report_sources.ReportUnavailable as exc:
        raise HTTPException(exc.status, exc.message) from None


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
    images = await _with_graphics(db, facts, existing, me)
    originals = await _with_originals(db, facts, body.originals, existing, me)
    generated = _generated(facts)
    generated.update({"report_awards": awards, "report_images": images, "report_originals": originals,
                      # Profil-Links (``/u/<name>``) sind Erwähnungen - dieselbe Regel wie beim Speichern im Editor.
                      "mentioned_user_ids": await _mentioned_user_ids_from_content(generated["content"], [])})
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
