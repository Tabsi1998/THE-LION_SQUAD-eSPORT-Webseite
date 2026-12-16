"""Sponsoring-Bericht und Verlängerungsangebot je Sponsor (#2723) - Verwaltung → Sponsoren, Bereich Inhalte oder Finanzen (je mit
Zwei-Faktor, Entscheidung vom 01.12.2026): Die Kassa macht den Bericht mit, die Sponsoren pflegt weiter die Redaktion.

Die Verwaltung liest Vorgaben, Leistungsnachweis, eigene Ergänzungen, Zahlen und Preise in einem Abruf, passt an und lädt das
PDF herunter; der Vorstand schickt es selbst. Gespeichert wird je Sponsor ein Entwurf (``sponsor_reports``) und eine Liste
eigener Ergänzungen (``sponsor_report_items``). Das Protokoll nennt nur Kennungen. Die Logik steht in
``services/sponsor_report.py``, das PDF in ``pdf_service.pdf_sponsor_report``.
"""
from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from auth import require_area
from database import get_db
from models import new_id, now_utc
from routes import sponsoring_routes
from services import sponsor_images, sponsor_report, sponsor_report_club, sponsor_utils
from services.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/api/sponsoring/reports", tags=["sponsoring"])
logger = logging.getLogger("tls.sponsor_report")

DAY_PATTERN = r"^\d{4}-\d{2}-\d{2}$"


class NumberRow(BaseModel):
    value: str = Field("", max_length=12)
    label: str = Field("", max_length=40)


class DraftBody(BaseModel):
    period_start: Optional[str] = Field(None, max_length=10)
    period_end: Optional[str] = Field(None, max_length=10)
    excluded: list[str] = Field(default_factory=list, max_length=sponsor_report.EXCLUDED_MAX)
    auto_numbers: list[str] = Field(default_factory=list, max_length=10)
    numbers: list[NumberRow] = Field(default_factory=list, max_length=sponsor_report.NUMBERS_MAX)
    current_amount: Optional[float] = Field(None, ge=0, le=sponsor_report.AMOUNT_MAX)
    offer_tier: Optional[str] = Field(None, max_length=20)
    offer_amount: Optional[float] = Field(None, ge=0, le=sponsor_report.AMOUNT_MAX)
    offer_start: Optional[str] = Field(None, max_length=10)
    offer_end: Optional[str] = Field(None, max_length=10)
    upgrade: bool = True
    upgrade_amount: Optional[float] = Field(None, ge=0, le=sponsor_report.AMOUNT_MAX)
    personal_text: str = Field("", max_length=sponsor_report.PERSONAL_TEXT_MAX)
    info_only: bool = False


class ItemBody(BaseModel):
    day: str = Field(..., pattern=DAY_PATTERN)
    event_id: Optional[str] = Field(None, max_length=80)
    text: str = Field(..., min_length=1, max_length=sponsor_report.ITEM_TEXT_MAX)


async def _sponsor(db, sid: str) -> dict:
    sponsor = await db.sponsors.find_one({"id": sid}, {"_id": 0})
    if not sponsor:
        raise HTTPException(404, "Sponsor nicht gefunden.")
    return sponsor


async def _log(db, me: dict, action: str, sid: str, **data) -> None:
    """Protokoll nur mit Kennungen - keine Namen, keine Texte, keine Beträge."""
    await db.audit_logs.insert_one({"id": new_id(), "action": action, "actor_id": me.get("id"), "target_id": sid, "data": data,
                                    "created_at": now_utc().isoformat()})


def _clean(body: dict) -> dict:
    draft = sponsor_report.clean_draft(body, sponsoring_routes.AUTO_NUMBERS)
    problem = sponsor_report.period_problem(draft)
    if problem:
        raise HTTPException(400, problem)
    return draft


async def _view(db, sponsor: dict, draft: dict | None = None, *, force_prices: bool = False) -> dict:
    """Alles für die Verwaltung: Sponsor, Entwurf (gespeichert oder Vorgabe), Nachweis, Ergänzungen, Zahlen, Preise, Leistungen
    je Stufe, Vereinsdaten - und das fertige Dokument, genau wie es ins PDF geht."""
    now = sponsor_report.today()
    offer = await sponsoring_routes._stored(db)
    defaults = sponsor_report.default_draft(sponsor, offer, now)
    stored = await db[sponsor_report.REPORTS].find_one({"sponsor_id": sponsor["id"]}, {"_id": 0})
    if draft is None:
        draft = {**defaults, **{key: stored[key] for key in defaults if stored and key in stored}}
    # Gezählt wird im gewählten Zeitraum (leer: die Vorgabe), aber nie vor dem Sponsor selbst - und so steht er im PDF.
    start, end = sponsor_report.effective_period(sponsor, draft, now)
    counted_draft = {**draft, "period_start": start.isoformat(), "period_end": end.isoformat()}
    sponsor = {**sponsor, "pdf_logo_url": sponsor_images.pick(sponsor, "logo", "light")[0]}
    proof = await sponsor_report.proof(db, sponsor, start, end, now)
    items = await sponsor_report.items_of(db, sponsor["id"], start, end)
    counted = await sponsoring_routes.counted_numbers(db)
    price_state = await sponsor_report.prices(db, force=force_prices)
    club = await sponsor_report.club_info(db)
    # Reichweite des Vereins (#3122) im selben Zeitraum, bis heute - wie der Leistungsnachweis.
    club_reach = await sponsor_report_club.collect(db, start, min(end, now))
    benefits = offer.get("benefits") or []
    tiers = [{"key": tier, "label": sponsor_report.TIER_LABELS[tier], "amount": (price_state["by_tier"].get(tier) or {}).get("amount"),
              "ref": sponsor_report.TIER_PRODUCTS[tier], "benefits": sponsor_report.benefits_for(benefits, tier)}
             for tier in sponsor_report.TIER_ASC]
    return {
        "sponsor": {key: sponsor.get(key) for key in ("id", "name", "tier", "contract_start", "contract_end", "contact_name", "contact_email",
                                                      "contact_phone", "source", "link", "show_on_home", "show_on_footer", "show_on_events",
                                                      "show_on_tv", "show_on_pdf", "show_in_emails", "show_on_stream", "is_active")}
                   | sponsor_utils.effective_placements(sponsor) | {"tier": sponsor_report.tier_of(sponsor), "logo_url": sponsor["pdf_logo_url"]},
        "draft": draft, "defaults": defaults, "saved": bool(stored),
        "updated_at": (stored or {}).get("updated_at"), "last_pdf_at": (stored or {}).get("last_pdf_at"),
        "proof": proof, "items": items, "event_choices": await sponsor_report.event_choices(db),
        "numbers": {"counted": counted, "labels": sponsoring_routes.AUTO_NUMBERS},
        "prices": price_state, "tiers": tiers, "offer_tiers": offer.get("tiers") or [],
        "upgrade_tier": sponsor_report.upgrade_tier(draft.get("offer_tier") or sponsor_report.tier_of(sponsor), benefits, price_state["by_tier"]),
        "club": club, "club_reach": sponsor_report_club.rows(club_reach),
        "document": sponsor_report.document(sponsor=sponsor, draft=counted_draft, proof_data=proof, items=items, counted=counted,
                                            labels=sponsoring_routes.AUTO_NUMBERS, benefits=benefits, price_state=price_state, club=club, now=now,
                                            club_reach=sponsor_report_club.lines(club_reach, set(draft.get("excluded") or []))),
    }


async def _save(db, sid: str, draft: dict, me: dict, **extra) -> None:
    stamp = now_utc().isoformat()
    await db[sponsor_report.REPORTS].update_one(
        {"sponsor_id": sid},
        {"$set": {**draft, "updated_at": stamp, "updated_by": me.get("id"), **extra},
         "$setOnInsert": {"id": new_id(), "sponsor_id": sid, "created_at": stamp, "created_by": me.get("id")}},
        upsert=True)


@router.get("/{sid}")
async def report_view(sid: str, refresh_prices: bool = False, me: dict = Depends(require_area("content", "finance"))):
    db = get_db()
    return await _view(db, await _sponsor(db, sid), force_prices=refresh_prices)


@router.post("/{sid}/preview")
async def report_preview(sid: str, body: DraftBody, me: dict = Depends(require_area("content", "finance"))):
    """Wie der Bericht mit diesen Angaben aussähe - ohne zu speichern (etwa nach einem anderen Zeitraum)."""
    db = get_db()
    return await _view(db, await _sponsor(db, sid), _clean(body.model_dump()))


@router.put("/{sid}")
async def report_save(sid: str, body: DraftBody, me: dict = Depends(require_area("content", "finance"))):
    db = get_db()
    sponsor = await _sponsor(db, sid)
    draft = _clean(body.model_dump())
    await _save(db, sid, draft, me)
    await _log(db, me, "sponsor_report.save", sid)
    return await _view(db, sponsor)


@router.post("/{sid}/pdf")
async def report_pdf(sid: str, body: DraftBody, request: Request, me: dict = Depends(require_area("content", "finance"))):
    """Das PDF mit genau diesen Angaben. Der Entwurf wird dabei gespeichert - so entsteht derselbe Bericht später wieder.
    „Letztes PDF“ steht erst, wenn das PDF wirklich entstanden ist."""
    import pdf_service
    from routes.export_routes import _pdf_branding

    await enforce_rate_limit(request, "sponsor_report:pdf", limit=60, window_seconds=3600, subject=me["id"])
    db = get_db()
    sponsor = await _sponsor(db, sid)
    draft = _clean(body.model_dump())
    await _save(db, sid, draft, me)
    view = await _view(db, sponsor, draft)
    try:
        data = pdf_service.pdf_sponsor_report(view["document"], pdf_branding=await _pdf_branding(db))
    except Exception as exc:  # ein PDF, das nicht entsteht, ist ein Fehler - der Entwurf bleibt gespeichert
        # Kennung aus der Datenbank, nicht aus der Adresse - nichts vom Aufrufer landet im Log.
        logger.exception("[sponsor-report] PDF für %s nicht erstellt: %s", sponsor.get("id"), type(exc).__name__)
        raise HTTPException(500, "Das PDF ließ sich nicht erstellen. Der Entwurf ist gespeichert.") from exc
    await db[sponsor_report.REPORTS].update_one({"sponsor_id": sid}, {"$set": {"last_pdf_at": now_utc().isoformat()}})
    await _log(db, me, "sponsor_report.pdf", sid)
    name = view["document"]["filename"]
    return Response(content=data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{name}"', "X-Content-Type-Options": "nosniff",
                             "Cache-Control": "no-store", "X-Report-Filename": name})


async def _check_event(db, event_id: str | None) -> str | None:
    clean = str(event_id or "").strip()
    if not clean:
        return None
    if not await db.events.find_one({"id": clean}, {"_id": 0, "id": 1}):
        raise HTTPException(400, "Dieses Event gibt es nicht.")
    return clean


@router.post("/{sid}/items")
async def add_item(sid: str, body: ItemBody, me: dict = Depends(require_area("content", "finance"))):
    """Eine eigene Ergänzung - was die Website nicht weiß (Rollup auf der Messe, Story am 12.05.). Bleibt für spätere Berichte."""
    db = get_db()
    await _sponsor(db, sid)
    if not sponsor_report.parse_day(body.day):
        raise HTTPException(400, "Bitte ein gültiges Datum angeben.")
    stamp = now_utc().isoformat()
    doc = {"id": new_id(), "sponsor_id": sid, "day": body.day, "event_id": await _check_event(db, body.event_id), "text": body.text.strip(),
           "created_at": stamp, "created_by": me.get("id"), "updated_at": stamp}
    if not doc["text"]:
        raise HTTPException(400, "Bitte beschreiben, was war.")
    await db[sponsor_report.ITEMS].insert_one(dict(doc))
    await _log(db, me, "sponsor_report.item_create", sid, item_id=doc["id"])
    return {"items": await sponsor_report.items_of(db, sid), "item_id": doc["id"]}


@router.patch("/{sid}/items/{item_id}")
async def update_item(sid: str, item_id: str, body: ItemBody, me: dict = Depends(require_area("content", "finance"))):
    db = get_db()
    if not await db[sponsor_report.ITEMS].find_one({"id": item_id, "sponsor_id": sid}, {"_id": 0, "id": 1}):
        raise HTTPException(404, "Ergänzung nicht gefunden.")
    if not sponsor_report.parse_day(body.day) or not body.text.strip():
        raise HTTPException(400, "Bitte Datum und Text angeben.")
    await db[sponsor_report.ITEMS].update_one({"id": item_id}, {"$set": {
        "day": body.day, "event_id": await _check_event(db, body.event_id), "text": body.text.strip(),
        "updated_at": now_utc().isoformat(), "updated_by": me.get("id")}})
    await _log(db, me, "sponsor_report.item_update", sid, item_id=item_id)
    return {"items": await sponsor_report.items_of(db, sid)}


@router.delete("/{sid}/items/{item_id}")
async def delete_item(sid: str, item_id: str, me: dict = Depends(require_area("content", "finance"))):
    db = get_db()
    removed = await db[sponsor_report.ITEMS].delete_one({"id": item_id, "sponsor_id": sid})
    if not removed.deleted_count:
        raise HTTPException(404, "Ergänzung nicht gefunden.")
    await _log(db, me, "sponsor_report.item_delete", sid, item_id=item_id)
    return {"items": await sponsor_report.items_of(db, sid)}
