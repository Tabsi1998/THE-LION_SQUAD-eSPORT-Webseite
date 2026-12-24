"""Server-rendered SEO/share previews for public SPA routes."""
from __future__ import annotations

from services.club_name import CLUB_NAME
import json
import os
import re
from datetime import datetime, timezone
from html import escape
from urllib.parse import unquote, urlparse

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from database import get_db
from services import event_entry, help_topics, site_texts
from services.gaming_platforms import platform_share_text, platforms_of
from services.league_scope import league_label
from services.news_channels import APP_ONLY_MESSAGE, in_channel
from services.slug_utils import find_by_slug_or_history
from services.svg_logo import raster_url
from services.visibility import user_can_see
from services.private_fields import private_projection
from services.usernames import can_be_a_username, profile_path, username_owner_id
from services.date_text import as_utc

# Ein Community-Profil, das Link-Vorschau und Weiterleitung kennen dürfen - wie ``/api/users/public``.
VISIBLE_PROFILE = {"privacy_public_profile": True, "is_active": True, "is_banned": {"$ne": True}}

router = APIRouter(prefix="/api/seo", tags=["seo"])

STAFF_HIDDEN_STATUSES = {"draft", "archived", "cancelled"}
MARKDOWN_RE = re.compile(r"(!?\[[^\]]*\]\([^)]+\)|[`*_>#~-]+|\r?\n+)")
HTML_RE = re.compile(r"<[^>]+>")
DEFAULT_SHARE_IMAGE = "/assets/brand/og-default.png"
DEFAULT_SHARE_IMAGE_SIZE = (1200, 630)  # frontend/public/assets/brand/og-default.png
DEFAULT_LOGO_IMAGE = "/assets/brand/tls-mascot.png"
DEFAULT_FAVICON = "/assets/brand/tls-favicon.png"
DEFAULT_FAVICON_LIGHT = "/assets/brand/tls-favicon-light.png"
DEFAULT_FAVICON_DARK = "/assets/brand/tls-favicon-dark.png"
DEFAULT_SITE_DESCRIPTION = (
    "THE LION SQUAD - eSPORTS ist ein Gaming und eSports Verein aus Tirol mit "
    "Community, Turnieren, Fast-Lap-Challenges, Events, Mitgliedschaft und Vereinsleben."
)


def effective_favicon_url(branding: dict) -> str:
    custom = branding.get("favicon_url") or branding.get("favicon_light_url") or branding.get("favicon_dark_url")
    if custom:
        return custom
    return DEFAULT_FAVICON


def effective_favicon_urls(branding: dict) -> dict:
    fallback = effective_favicon_url(branding)
    return {
        "light": branding.get("favicon_light_url") or DEFAULT_FAVICON_LIGHT,
        "dark": branding.get("favicon_dark_url") or DEFAULT_FAVICON_DARK,
        "default": fallback,
    }


def effective_logo_url(branding: dict) -> str:
    return (
        branding.get("logo_url")
        or branding.get("logo_light_url")
        or branding.get("logo_dark_url")
        or branding.get("mascot_url")
        or DEFAULT_LOGO_IMAGE
    )


def effective_share_image_url(branding: dict) -> str:
    return (
        branding.get("share_banner_url")
        or branding.get("logo_url")
        or branding.get("logo_light_url")
        or branding.get("logo_dark_url")
        or branding.get("mascot_url")
        or DEFAULT_SHARE_IMAGE
    )


@router.get("/preview")
async def seo_preview(path: str, request: Request):
    redirect_url = await resolve_slug_redirect(path, request)
    if redirect_url:
        return RedirectResponse(url=redirect_url, status_code=301)
    meta = await resolve_meta(path, request)
    html = render_preview_html(meta)
    robots = meta.get("robots") or "index, follow"
    return HTMLResponse(
        content=html,
        headers={
            "Cache-Control": "public, max-age=300",
            "X-Robots-Tag": robots,
        },
    )


@router.get("/meta")
async def seo_meta(path: str, request: Request):
    redirect_url = await resolve_slug_redirect(path, request)
    if redirect_url:
        return JSONResponse({"redirect": redirect_url, "canonical": redirect_url})
    meta = await resolve_meta(path, request)
    # Der volle Seitentext gehört nur in die Crawler-Vorschau, nicht in die Meta-Antwort der Website (#545).
    meta.pop("body_html", None)
    return JSONResponse(meta)


async def resolve_slug_redirect(raw_path: str, request: Request) -> str | None:
    path = normalize_path(raw_path)
    parts = [part for part in path.strip("/").split("/") if part]
    db = get_db()
    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0}) or {}
    # Weiterleitungen gehen auf die eingestellte Domain, ohne sie nur auf den Pfad (relativ) - die Adresse der Anfrage
    # bestimmt nie das Ziel.
    origin = configured_origin(branding)

    if len(parts) == 1:
        first = parts[0].lower()
        if first == "f1":
            return f"{origin}/fastlap"
        if first == "gallery":
            return f"{origin}/galerie"
        return None

    if len(parts) < 2:
        return None

    first = parts[0].lower()
    slug = unquote(parts[1])
    suffix = "/" + "/".join(parts[2:]) if len(parts) > 2 else ""

    # Geänderter Benutzername (#2700): Der alte Profil-Link führt 90 Tage zum neuen - nur bei öffentlichem Profil.
    if first in {"u", "players"} and can_be_a_username(slug):
        owner_id = await username_owner_id(db, slug, VISIBLE_PROFILE)
        owner = await db.users.find_one({"id": owner_id}, {"_id": 0, "username": 1}) if owner_id else None
        current = str((owner or {}).get("username") or "")
        if current and current.lower() != slug.lower():
            return f"{origin}{profile_path(current)}{suffix}"
        return None

    if first == "seasons" and slug == "current":
        season = await db.seasons.find_one({"status": "active", "slug": {"$exists": True}}, {"_id": 0}, sort=[("start_date", -1)])
        if not season:
            season = await db.seasons.find_one({"status": {"$ne": "draft"}, "slug": {"$exists": True}}, {"_id": 0}, sort=[("start_date", -1)])
        if season and season.get("slug"):
            return f"{origin}/seasons/{season['slug']}"

    route_map = {
        "news": (db.news_posts, "/news"),
        "events": (db.events, "/events"),
        "tournaments": (db.tournaments, "/tournaments"),
        "fastlap": (db.f1_challenges, "/fastlap"),
        "f1": (db.f1_challenges, "/fastlap"),
        "seasons": (db.seasons, "/seasons"),
        "gallery": (db.gallery_albums, "/galerie"),
        "galerie": (db.gallery_albums, "/galerie"),
        "members": (db.club_member_profiles, "/members"),
    }
    item = route_map.get(first)
    if not item:
        return None

    collection, public_prefix = item
    doc, _ = await find_by_slug_or_history(collection, slug, {"_id": 0})
    current_slug = doc.get("slug") if doc else None
    if not current_slug:
        return None
    canonical_prefix_redirect = first in {"f1", "gallery"}
    if current_slug == slug and not canonical_prefix_redirect:
        return None
    if not await is_redirectable_public_doc(first, doc):
        return None

    if first in {"news", "events", "fastlap", "f1", "seasons", "gallery", "galerie", "members"}:
        suffix = ""
    return f"{origin}{public_prefix}/{current_slug}{suffix}"


async def is_redirectable_public_doc(route: str, doc: dict) -> bool:
    if route == "news":
        # „Nur App“ (#1532): die alte Adresse führt nicht auf die neue - die Website zeigt die News ohnehin nicht.
        return bool(doc.get("published", True) and is_public_visibility(doc) and is_published_now(doc) and in_channel(doc, "web"))
    if route == "events":
        return bool(doc.get("status") != "draft" and is_public_visibility(doc))
    if route == "tournaments":
        return bool(
            doc.get("status") != "draft"
            and doc.get("is_public") is not False
            and await user_can_see(None, doc.get("visibility") or "public")
        )
    if route in {"fastlap", "f1"}:
        return bool(doc.get("status") != "draft" and is_public_visibility(doc))
    if route == "seasons":
        return bool(doc.get("status") != "draft")
    if route in {"gallery", "galerie"}:
        return bool(doc.get("published", True) and is_public_visibility(doc))
    if route == "members":
        return bool(doc.get("is_active") is not False)
    return True


async def resolve_meta(raw_path: str, request: Request) -> dict:
    path = normalize_path(raw_path)
    db = get_db()
    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0}) or {}
    origin = public_origin(request, branding)
    canonical = f"{origin}{path}"
    site_name = branding.get("club_name") or CLUB_NAME
    default_description = branding.get("site_description") or DEFAULT_SITE_DESCRIPTION
    default_image = absolute_url(effective_share_image_url(branding), origin)
    default_logo = absolute_url(effective_logo_url(branding), origin)
    favicon_value = effective_favicon_url(branding)
    favicon = absolute_url(favicon_value, origin) if favicon_value else ""
    favicon_urls = effective_favicon_urls(branding)

    meta = {
        "title": branding.get("site_title") or "THE LION SQUAD - eSPORTS",
        "description": default_description,
        "image": default_image,
        "logo": default_logo,
        "favicon": favicon,
        "favicon_light": absolute_url(favicon_urls["light"], origin) if favicon_urls.get("light") else "",
        "favicon_dark": absolute_url(favicon_urls["dark"], origin) if favicon_urls.get("dark") else "",
        "url": canonical,
        "canonical": canonical,
        "site_name": site_name,
        "type": "website",
        "locale": "de_AT",
        "robots": "index, follow",
        "google_site_verification": branding.get("google_site_verification") or "",
        "msvalidate_01": branding.get("msvalidate_01") or "",
        "json_ld": website_json_ld(origin, site_name, default_description, default_image, default_logo, branding),
    }

    parts = [part for part in path.strip("/").split("/") if part]
    if not parts:
        # Startseite für Prüfer ohne JavaScript (#545): Zweck, „ohne Anmeldung“, App, Rechtliches.
        meta["body_html"] = site_texts.page_html(site_texts.home_page(branding, site_name, default_description, str(branding.get("play_store_url") or "").strip()))
        return meta

    first = parts[0].lower()
    slug = unquote(parts[1]) if len(parts) > 1 else ""

    if first == "news" and slug:
        return await news_meta(db, slug, meta, origin)
    if first == "events" and slug:
        return await event_meta(db, slug, meta, origin)
    if first == "tournaments" and slug and len(parts) > 3 and parts[2].lower() == "ergebnis":
        return await result_share_meta(db, slug, unquote(parts[3]), meta, origin)
    if first == "tournaments" and slug:
        suffix = parts[2].lower() if len(parts) > 2 else ""
        return await tournament_meta(db, slug, suffix, meta, origin)
    if first == "fastlap" and slug:
        return await fastlap_meta(db, slug, meta, origin)
    if first == "seasons" and slug:
        return await season_meta(db, slug, meta, origin)
    if first == "liga" and slug and len(parts) > 2:
        # Regelseite (#1646): „regeln“ ist als Season-Adresse reserviert.
        if parts[2].lower() == "regeln":
            return await league_rules_meta(db, slug, None, meta, origin)
        if len(parts) > 3 and parts[3].lower() == "regeln":
            return await league_rules_meta(db, slug, unquote(parts[2]), meta, origin)
        # Unterseiten der Season (#2268): Spieltage und Teams mit eigener Adresse und eigenem Titel.
        section = parts[3].lower() if len(parts) > 3 and parts[3].lower() in LEAGUE_SEASON_SECTIONS else None
        return await league_season_meta(db, slug, unquote(parts[2]), meta, origin, section)
    if first in {"gallery", "galerie"} and slug:
        return await gallery_meta(db, slug, meta, origin)
    if first == "teams" and slug:
        return await team_meta(db, slug, meta, origin)
    if first == "members" and slug:
        return await member_profile_meta(db, slug, meta, origin)
    if first in {"u", "players"} and slug:
        return await user_profile_meta(db, slug, meta, origin)
    if first == "references" and slug == "series" and len(parts) > 5 and parts[4] == "runde":
        return await reference_round_meta(db, unquote(parts[2]), unquote(parts[3]), parts[5], meta, origin)
    if first == "references" and slug == "series" and len(parts) > 3:
        return await reference_series_meta(db, unquote(parts[2]), unquote(parts[3]), meta, origin)
    if first == "references" and slug:
        return await reference_meta(db, slug, meta, origin)
    if first == "achievements" and slug == "a" and len(parts) > 2:
        return await achievement_share_meta(db, unquote(parts[2]), meta, origin)
    if first in {"faq", "hilfe"}:
        return help_meta(slug.lower(), len(parts), meta, origin)

    static = static_page_meta(first, meta)
    if static:
        if first == "membership" and len(parts) > 1:
            specific = static_page_meta("/".join(parts[:2]), meta)
            if specific:
                return add_breadcrumbs(specific, origin, [("Mitgliedschaft", "/membership")], specific.get("breadcrumb_label"))
            raise HTTPException(404, "SEO-Vorschau nicht gefunden.")
        if first == "membership":
            raise HTTPException(404, "SEO-Vorschau nicht gefunden.")
        if first in site_texts.PAGES:
            # Rechtstexte vollständig (#545): Google prüft die Datenschutzerklärung als Crawler - ein Satz reicht nicht.
            legal, facts = await site_texts.legal_context(db)
            static["body_html"] = site_texts.page_html(site_texts.legal_page(first, legal, facts))
        return add_breadcrumbs(static, origin, current_label=static.get("breadcrumb_label"))
    raise HTTPException(404, "SEO-Vorschau nicht gefunden.")


# Link-Vorschau für Inhalte, die nicht öffentlich sind (#347). Früher bekam WhatsApp hier ein
# 404 - also gar keine Vorschau, was kaputt aussah. Jetzt gibt es eine neutrale Karte: Art des
# Inhalts, Vereinsname, das Teilen-Bild des Vereins. Titel, Datum, Ort und Bild des Inhalts
# stehen nur darin, wenn der Autor es für genau diesen Eintrag erlaubt hat (`share_preview`) -
# und nie für Internes (nur Vorstand). Nie in Suchmaschinen, nie für Entwürfe.
RESTRICTED_KINDS = {
    "news": ("News für Mitglieder", "Diese News ist nur für Mitglieder sichtbar. Melde dich an, um sie zu lesen."),
    "event": ("Vereinsevent", "Dieses Event ist nur für Mitglieder sichtbar. Melde dich an, um Details und Anmeldung zu sehen."),
    "tournament": ("Turnier für Mitglieder", "Dieses Turnier ist nicht öffentlich. Melde dich an, um es zu sehen."),
    "league": ("Liga für Mitglieder", "Diese Liga ist nicht öffentlich. Melde dich an, um sie zu sehen."),
    "fastlap": ("Fast Lap für Mitglieder", "Diese Challenge ist nicht öffentlich. Melde dich an, um sie zu sehen."),
    "gallery": ("Galerie für Mitglieder", "Dieses Album ist nur für Mitglieder sichtbar. Melde dich an, um die Bilder zu sehen."),
}
SHAREABLE_VISIBILITIES = {"community", "members"}


def restricted_meta(kind: str, item: dict, base: dict, origin: str, canonical: str, *,
                    title: str | None = None, image: str | None = None, details: list | None = None) -> dict:
    label, hint = RESTRICTED_KINDS[kind]
    allowed = bool(item.get("share_preview")) and (item.get("visibility") in SHAREABLE_VISIBILITIES)
    meta = {**base, "url": canonical, "canonical": canonical, "robots": "noindex, nofollow", "type": "website"}
    if allowed and title:
        shown_details = " · ".join(str(part) for part in (details or []) if part)
        meta["title"] = f"{title} · {base['site_name']}"
        meta["description"] = clean_text(f"{label}{' · ' + shown_details if shown_details else ''}. {hint}")
        if image:
            meta["image"] = absolute_url(image, origin)
    else:
        meta["title"] = f"{label} · {base['site_name']}"
        meta["description"] = hint
    # Keine strukturierten Daten zum Inhalt - nur die allgemeinen der Website aus `base`.
    return meta


def app_only_meta(post: dict, base: dict, origin: str, slug: str) -> dict:
    """Link-Vorschau einer News „nur App“ (#1532): Wer einen Link aus der App teilt, bekommt eine Karte statt nichts -
    ohne Titel, Text und Bild der News und nie in Suchmaschinen. Die Seite selbst schreibt den Hinweis mit Link zur App."""
    canonical = f"{origin}/news/{post.get('slug') or slug}"
    return {**base, "url": canonical, "canonical": canonical, "robots": "noindex, nofollow", "type": "website",
            "title": f"News in der LionsAPP · {base['site_name']}", "description": APP_ONLY_MESSAGE}


async def news_meta(db, slug: str, base: dict, origin: str) -> dict:
    post, _ = await find_by_slug_or_history(db.news_posts, slug, {"_id": 0})
    if not post or not post.get("published", True) or not is_published_now(post):
        raise HTTPException(404, "SEO-Vorschau nicht gefunden.")
    on_web = in_channel(post, "web")
    if not is_public_visibility(post):
        # Zuerst die Sichtbarkeit (#347); eine News nur für die App zeigt dabei nie Titel oder Bild - auch nicht mit der
        # Freigabe fürs Teilen (#1532).
        shown = post if on_web else {**post, "share_preview": False}
        return restricted_meta("news", shown, base, origin, f"{origin}/news/{post.get('slug') or slug}",
                               title=post.get("title"), image=post.get("banner_url"))
    if not on_web:
        return app_only_meta(post, base, origin, slug)
    description = seo_description(
        post.get("excerpt") or post.get("content") or post.get("title"),
        prefix=post.get("category") or "News",
        details=[format_date_label(post.get("published_at") or post.get("created_at"))],
    )
    image = absolute_url(post.get("banner_url") or base["image"], origin)
    canonical = f"{origin}/news/{post.get('slug') or slug}"
    meta = {
        **base,
        "title": f"{post.get('title')} · {base['site_name']}",
        "description": description,
        "image": image,
        "url": canonical,
        "canonical": canonical,
        "type": "article",
        "published_time": post.get("published_at") or post.get("created_at"),
        "modified_time": post.get("updated_at"),
    }
    meta["json_ld"] = {
        "@context": "https://schema.org",
        "@type": "NewsArticle",
        "headline": post.get("title"),
        "description": description,
        "image": [image],
        "datePublished": post.get("published_at") or post.get("created_at"),
        "dateModified": post.get("updated_at") or post.get("published_at") or post.get("created_at"),
        "author": {"@type": "Organization", "name": base["site_name"]},
        "publisher": {"@type": "Organization", "name": base["site_name"], "logo": {"@type": "ImageObject", "url": base.get("logo") or base["image"]}},
        "mainEntityOfPage": meta["canonical"],
    }
    return add_breadcrumbs(meta, origin, [("News", "/news")], post.get("title"))


def _event_places(event: dict, fallback_name: str):
    from services.event_locations import address_line, event_locations

    places = [
        {"@type": "Place", "name": clean_text(place.get("name") or fallback_name), "address": clean_text(address_line(place) or place.get("name") or fallback_name)}
        for place in event_locations(event)
    ]
    if not places:
        return {"@type": "Place", "name": fallback_name, "address": fallback_name}
    return places[0] if len(places) == 1 else places


# Strukturierte Daten für Termine (#1688): Status, Zeiten in Wiener Zeit, Anmeldung - derselbe Stand wie auf der Seite.
SCHEMA_EVENT_STATUS = {"cancelled": "https://schema.org/EventCancelled"}
SCHEMA_ATTENDANCE = {
    "local": "https://schema.org/OfflineEventAttendanceMode",
    "online": "https://schema.org/OnlineEventAttendanceMode",
    "hybrid": "https://schema.org/MixedEventAttendanceMode",
}


def schema_event_status(item: dict) -> str:
    """Abgesagt heißt in schema.org ``EventCancelled``; alles andere, was öffentlich ist, ist angesetzt."""
    return SCHEMA_EVENT_STATUS.get(item.get("status"), "https://schema.org/EventScheduled")


def schema_moment(value) -> str | None:
    """Ein Zeitpunkt nach ISO 8601 mit Wiener Zone („2026-05-23T18:00:00+02:00“), ein reiner Tag bleibt der Tag.
    Gespeichertes ohne Zone gilt als Wiener Uhr (``date_text.as_vienna``) - Suchmaschinen sollen die Uhrzeit nicht raten."""
    from services.date_text import as_vienna, is_pure_day

    if is_pure_day(value):
        return str(value).strip()[:10]
    local = as_vienna(value)
    return local.replace(microsecond=0).isoformat() if local else None


def schema_offer(item: dict, kind: str, url: str) -> dict | None:
    """Die Anmeldung als ``Offer`` - nur solange sie offen ist oder noch öffnet (``public_phase``), nie bei Absage."""
    from services.public_phase import derive_public_phase

    state = derive_public_phase(item, kind).get("state")
    if state not in ("registration_open", "registration_pending"):
        return None
    opens = item.get("registration_opens_at") if kind == "event" else item.get("registration_open_from")
    offer = {
        "@type": "Offer",
        "url": url,
        "availability": "https://schema.org/InStock" if state == "registration_open" else "https://schema.org/PreOrder",
    }
    valid_from = schema_moment(opens)
    if valid_from:
        offer["validFrom"] = valid_from
    return offer


def compact_json_ld(data: dict) -> dict:
    """Leere Angaben weglassen - ``"endDate": null`` ist für den Prüfer von Google ein Fehler, kein fehlender Wert."""
    return {key: value for key, value in data.items() if value not in (None, "", [])}


async def event_meta(db, slug: str, base: dict, origin: str) -> dict:
    event, _ = await find_by_slug_or_history(db.events, slug, {"_id": 0})
    if not event or event.get("status") == "draft":
        raise HTTPException(404, "SEO-Vorschau nicht gefunden.")
    if not is_public_visibility(event):
        return restricted_meta("event", event, base, origin, f"{origin}/events/{event.get('slug') or slug}",
                               title=event.get("name"), image=event.get("banner_url"),
                               details=[format_date_label(event.get("start_date")), event.get("location")])
    description = seo_description(
        event.get("description") or event.get("program") or event.get("name"),
        prefix="Gaming Event",
        details=[event.get("location"), format_date_label(event.get("start_date"))],
    )
    image = absolute_url(event.get("banner_url") or base["image"], origin)
    place = event.get("location") or CLUB_NAME
    canonical = f"{origin}/events/{event.get('slug') or slug}"
    meta = {
        **base,
        "title": f"{event.get('name')} · {base['site_name']}",
        "description": description,
        "image": image,
        "url": canonical,
        "canonical": canonical,
        "type": "website",  # og:type kennt kein „event“ (#1688), der Termin steht im JSON-LD
    }
    registration_url = event.get("registration_url")
    if not (isinstance(registration_url, str) and registration_url.startswith(("https://", "http://"))):
        registration_url = canonical
    meta["json_ld"] = compact_json_ld({
        "@context": "https://schema.org",
        "@type": "Event",
        "name": event.get("name"),
        "description": description,
        "image": [image],
        "startDate": schema_moment(event.get("start_date")),
        "endDate": schema_moment(event.get("end_date")),
        "eventStatus": schema_event_status(event),
        "eventAttendanceMode": SCHEMA_ATTENDANCE["hybrid" if event.get("is_hybrid") else ("online" if event.get("is_online") else "local")],
        # Mehrere Standorte (#203): schema.org erlaubt eine Liste von Orten.
        "location": _event_places(event, place),
        "organizer": {"@type": "Organization", "name": event.get("organizer_name") or base["site_name"], "url": event.get("organizer_url") or origin},
        # Fremder Veranstalter (#1689): sein Eintritt mit Preis und Ticket-Link; sonst die Anmeldung (#1688).
        "offers": event_entry.json_ld_offer(event, canonical) or schema_offer(event, "event", registration_url),
        "url": meta["canonical"],
    })
    return add_breadcrumbs(meta, origin, [("Events", "/events")], event.get("name"))


async def tournament_meta(db, slug: str, suffix: str, base: dict, origin: str) -> dict:
    tournament, _ = await find_by_slug_or_history(db.tournaments, slug, {"_id": 0})
    if not tournament or tournament.get("status") == "draft":
        raise HTTPException(404, "SEO-Vorschau nicht gefunden.")
    if tournament.get("is_public") is False or not await user_can_see(None, tournament.get("visibility") or "public"):
        return restricted_meta("tournament", tournament, base, origin, f"{origin}/tournaments/{tournament.get('slug') or slug}")
    suffix_label = {"bracket": "Turnierbaum", "matches": "Spielplan", "standings": "Rangliste"}.get(suffix)
    title = tournament.get("title") or "Turnier"
    description = seo_description(
        tournament.get("description") or tournament.get("rules") or title,
        # Liga (docs/LIGA.md): eine Staffel heißt in der Vorschau „Liga · Staffel A“ statt „eSports Turnier“.
        prefix=league_label(tournament) or "eSports Turnier",
        details=[
            tournament_game_label(tournament),
            format_date_label(tournament.get("start_date")),
            participant_label(tournament),
        ],
    )
    image = absolute_url(tournament.get("banner_url") or base["image"], origin)
    current_slug = tournament.get("slug") or slug
    suffix_path = f"/{suffix}" if suffix else ""
    canonical = f"{origin}/tournaments/{current_slug}{suffix_path}"
    meta = {
        **base,
        "title": f"{title}{' · ' + suffix_label if suffix_label else ''} · {base['site_name']}",
        "description": description,
        "image": image,
        "url": canonical,
        "canonical": canonical,
        "type": "website",
    }
    page_url = f"{origin}/tournaments/{current_slug}"
    mode = tournament.get("event_mode") if tournament.get("event_mode") in SCHEMA_ATTENDANCE else "online"
    venue = {"@type": "Place", "name": tournament.get("location") or base["site_name"],
             "address": tournament.get("location") or base["site_name"]}
    online = {"@type": "VirtualLocation", "url": page_url}
    meta["json_ld"] = compact_json_ld({
        "@context": "https://schema.org",
        "@type": "SportsEvent",
        "name": title,
        "description": description,
        "image": [image],
        "startDate": schema_moment(tournament.get("start_date")),
        "endDate": schema_moment(tournament.get("end_date")),
        "eventStatus": schema_event_status(tournament),
        "eventAttendanceMode": SCHEMA_ATTENDANCE[mode],
        "sport": tournament_game_label(tournament) or "eSports",
        "location": {"local": venue, "online": online, "hybrid": [venue, online]}[mode],
        "organizer": {"@type": "Organization", "name": base["site_name"], "url": origin},
        "offers": schema_offer(tournament, "tournament", page_url),
        "url": meta["canonical"],
    })
    parents = [("Turniere", "/tournaments")]
    if suffix_label:
        parents.append((title, f"/tournaments/{current_slug}"))
    return add_breadcrumbs(meta, origin, parents, suffix_label or title)


async def fastlap_meta(db, slug: str, base: dict, origin: str) -> dict:
    challenge, _ = await find_by_slug_or_history(db.f1_challenges, slug, {"_id": 0})
    if not challenge or challenge.get("status") == "draft":
        raise HTTPException(404, "SEO-Vorschau nicht gefunden.")
    if not is_public_visibility(challenge):
        return restricted_meta("fastlap", challenge, base, origin, f"{origin}/fastlap/{challenge.get('slug') or slug}")
    description = seo_description(
        challenge.get("description") or challenge.get("rules") or challenge.get("title"),
        prefix="F1 Fast-Lap-Challenge",
        details=[
            # Crossplay (#2679): mehrere Plattformen als „Crossplay: PC, PS5, Xbox Series“, alte Texte zerlegt.
            platform_share_text(platforms_of(challenge)),
            format_date_label(challenge.get("start_date")),
            track_label(challenge),
        ],
    )
    image = absolute_url(challenge.get("banner_url") or base["image"], origin)
    canonical = f"{origin}/fastlap/{challenge.get('slug') or slug}"
    meta = {
        **base,
        "title": f"{challenge.get('title')} · {base['site_name']}",
        "description": description,
        "image": image,
        "url": canonical,
        "canonical": canonical,
        "type": "website",
    }
    # Wie Events und Turniere (#1688): Wiener Zeit, Absage als Status, keine leeren Angaben.
    meta["json_ld"] = compact_json_ld({
        "@context": "https://schema.org",
        "@type": "SportsEvent",
        "name": challenge.get("title"),
        "description": description,
        "image": [image],
        "startDate": schema_moment(challenge.get("start_date")),
        "endDate": schema_moment(challenge.get("end_date")),
        "eventStatus": schema_event_status(challenge),
        "eventAttendanceMode": SCHEMA_ATTENDANCE["online"],
        "sport": "eSports Racing",
        "location": {"@type": "VirtualLocation", "url": meta["canonical"]},
        "organizer": {"@type": "Organization", "name": base["site_name"], "url": origin},
        "url": meta["canonical"],
    })
    return add_breadcrumbs(meta, origin, [("Fast Lap", "/fastlap")], challenge.get("title"))


async def season_meta(db, slug: str, base: dict, origin: str) -> dict:
    season, _ = await find_by_slug_or_history(db.seasons, slug, {"_id": 0})
    if not season or season.get("status") == "draft":
        raise HTTPException(404, "SEO-Vorschau nicht gefunden.")
    description = seo_description(
        season.get("description") or season.get("name"),
        prefix="Jahreswertung",
        details=[season.get("year") or season.get("season_year")],
    )
    image = absolute_url(season.get("banner_url") or base["image"], origin)
    canonical = f"{origin}/seasons/{season.get('slug') or slug}"
    meta = {
        **base,
        "title": f"{season.get('name')} · {base['site_name']}",
        "description": description,
        "image": image,
        "url": canonical,
        "canonical": canonical,
        "type": "website",
    }
    meta["json_ld"] = webpage_json_ld(meta)
    return add_breadcrumbs(meta, origin, [("Jahreswertung", "/seasons")], season.get("name"))


async def league_rules_meta(db, league_slug: str, season_slug: str | None, base: dict, origin: str) -> dict:
    """Regelseite (#1646): wie die Ligaseite - öffentlich mit Titel, „Nur Mitglieder“ neutral ohne Index, sonst 404. Die Seite der Liga
    richtet sich nach ihren Seasons."""
    league = await db.leagues.find_one({"slug": league_slug, "status": "active"}, {"_id": 0})
    query = {"league_id": (league or {}).get("id"), "status": {"$ne": "archived"}}
    rows = await db.league_seasons.find({**query, **({"slug": season_slug} if season_slug else {})}, {"_id": 0}).to_list(200) if league else []
    visibilities = {row.get("visibility") or "off" for row in rows}
    if not visibilities & {"public", "members"}:
        raise HTTPException(404, "SEO-Vorschau nicht gefunden.")
    path = f"{league['slug']}/{season_slug}/regeln" if season_slug else f"{league['slug']}/regeln"
    canonical = f"{origin}/liga/{path}"
    if "public" not in visibilities:
        return restricted_meta("league", rows[0], base, origin, canonical)
    name = " ".join(str(part) for part in (league.get("name"), rows[0].get("name") if season_slug else None) if part)
    title = f"Regeln {name}"
    meta = {**base, "title": f"{title} · {base['site_name']}", "url": canonical, "canonical": canonical, "type": "website",
            "description": clean_text(f"Das Regelwerk der {name}: Inhaltsverzeichnis, Änderungen je Version und PDF.")}
    meta["json_ld"] = webpage_json_ld(meta)
    return add_breadcrumbs(meta, origin, [("Liga", "/liga")], title)


async def league_signup_details(db, season: dict) -> list[str]:
    """Bei offener Anmeldung (#2324): „Anmeldung bis …“ und die freien Startplätze - sonst nichts."""
    from services import league_applications
    from services.calendar_items import vienna

    block = await league_applications.public_block(db, season)
    if not block or block["state"] != league_applications.OPEN:
        return []
    details = [f"Anmeldung bis {vienna(block['closes_at'])}"]
    if block.get("slots"):
        details.append(f"{block['slots_free']} von {block['slots']} Startplätzen frei" if block.get("slots_free")
                       else "Alle Startplätze vergeben")
    return details


# Unterseiten der Season (#2268): Adresse → Name in Titel und Brotkrumen, Satz für die Vorschau. „regeln“ hat eigene Metadaten.
LEAGUE_SEASON_SECTIONS = {
    "spieltage": ("Spieltage", "Spielplan Woche für Woche mit Ergebnissen, Maps und Modi"),
    "teams": ("Teams", "Alle Teams der Season nach Liga und Staffel"),
}


async def league_play_text(db, league: dict, season: dict) -> str:
    """Was gespielt wird (#2268), ein Satz für die Teilen-Karte: „Best of 3 · 4 gegen 4 · Stellung, Suchen & Zerstören und Kontrolle“.
    Leer ohne Angaben."""
    game = await db.games.find_one({"id": league.get("game_id")}, {"_id": 0, "name": 1, "match_modes": 1}) or {}
    labels = {row.get("mode"): row.get("label") or row.get("mode") for row in game.get("match_modes") or [] if isinstance(row, dict)}
    modes = [labels.get(key) or key for key in dict.fromkeys(season.get("game_mode_order") or []) if key]
    size = season.get("team_size")
    parts = [game.get("name"), f"Best of {season['best_of']}" if season.get("best_of") else None,
             f"{size} gegen {size}" if size else None,
             (", ".join(modes[:-1]) + f" und {modes[-1]}" if len(modes) > 1 else modes[0]) if modes else None]
    return " · ".join(str(part) for part in parts if part)


async def league_season_meta(db, league_slug: str, season_slug: str, base: dict, origin: str, section: str | None = None) -> dict:
    """Ligaseite (P5, #1625): öffentlich mit Titel und Zeitraum; „Nur Mitglieder“ als neutrale Karte ohne Index;
    „aus“, „Nur Turnierleitung“ und Unbekanntes 404. ``section``: eine Unterseite (#2268, ``LEAGUE_SEASON_SECTIONS``) mit eigener
    Adresse und eigenem Titel - gleiche Sichtbarkeit, gleiches Bild."""
    from services.league_look import effective as effective_look
    from services.league_look import effective_banner_url
    from services.league_service import season_end

    league = await db.leagues.find_one({"slug": league_slug, "status": "active"}, {"_id": 0})
    season = await db.league_seasons.find_one({"league_id": league["id"], "slug": season_slug},
                                              {"_id": 0}) if league else None
    # „aus“ und „Nur Turnierleitung“ wie „gibt es nicht“ - von außen lässt sich nicht erraten, ob es die Season gibt.
    if not season or season.get("status") == "archived" or (season.get("visibility") or "off") in ("off", "admins"):
        raise HTTPException(404, "SEO-Vorschau nicht gefunden.")
    page = LEAGUE_SEASON_SECTIONS.get(section or "")
    canonical = f"{origin}/liga/{league['slug']}/{season['slug']}" + (f"/{section}" if page else "")
    title = f"{league.get('name')} {season.get('name')}"
    if season.get("visibility") != "public":
        return restricted_meta("league", season, base, origin, canonical)
    # Teilen-Karte bei offener Anmeldung (#2324): Anmeldeschluss und freie Plätze stehen vorn - so wirbt der Link in Discord
    # und WhatsApp für die Anmeldung.
    signup = await league_signup_details(db, season)
    play = await league_play_text(db, league, season)
    description = seo_description(
        f"{page[1]}. {play}" if page else (play or season.get("rules_text") or title),
        prefix="Liga",
        details=[*signup, format_date_label(season.get("start_date")), format_date_label(season_end(season))],
    )
    shown_title = f"{title} · Anmeldung offen" if signup else title
    if season.get("status") == "cancelled":
        # Abgesagt (#2607): Die Teilen-Karte wirbt nicht mehr - sie sagt die Absage mit Grund.
        shown_title = f"{title} · Abgesagt"
        description = seo_description(f"Abgesagt: {season.get('cancel_reason') or 'ohne Angabe'}", prefix="Liga",
                                      details=[format_date_label(season.get("cancelled_at"))])
    if page:
        shown_title = f"{page[0]} · {title}"
    meta = {**base, "title": f"{shown_title} · {base['site_name']}", "description": description, "url": canonical,
            "canonical": canonical, "type": "website"}
    # Gestaltung (#2107): die Vorschaukarte zeigt das Banner der Season bzw. Liga, sonst das Emblem (#2324), sonst das Bild
    # der Seite.
    look = effective_look(league, season)
    picture = effective_banner_url(league, season) or look.get("emblem_url")
    if picture:
        meta["image"] = absolute_url(picture, origin)
    meta["json_ld"] = webpage_json_ld(meta)
    if page:
        return add_breadcrumbs(meta, origin, [("Liga", "/liga"), (title, f"/liga/{league['slug']}/{season['slug']}")], page[0])
    return add_breadcrumbs(meta, origin, [("Liga", "/liga")], title)


async def gallery_meta(db, slug: str, base: dict, origin: str) -> dict:
    album, _ = await find_by_slug_or_history(db.gallery_albums, slug, {"_id": 0})
    if not album or not album.get("published", True):
        raise HTTPException(404, "SEO-Vorschau nicht gefunden.")
    if not is_public_visibility(album):
        return restricted_meta("gallery", album, base, origin, f"{origin}/galerie/{album.get('slug') or slug}")
    photo = await db.gallery_photos.find_one({"album_id": album.get("id")}, {"_id": 0}, sort=[("order_index", 1)])
    photo_count = album.get("photo_count")
    image = absolute_url(album.get("cover_url") or (photo or {}).get("thumbnail_url") or (photo or {}).get("image_url") or base["image"], origin)
    canonical = f"{origin}/galerie/{album.get('slug') or slug}"
    meta = {
        **base,
        "title": f"{album.get('title')} · Galerie · {base['site_name']}",
        "description": seo_description(
            album.get("description") or "Fotos und Eindrücke von THE LION SQUAD - eSPORTS.",
            prefix="Galerie",
            details=[f"{photo_count} Fotos" if isinstance(photo_count, int) and photo_count > 0 else None],
        ),
        "image": image,
        "url": canonical,
        "canonical": canonical,
        "type": "website",
    }
    meta["json_ld"] = webpage_json_ld(meta)
    return add_breadcrumbs(meta, origin, [("Galerie", "/galerie")], album.get("title"))


async def team_meta(db, team_id: str, base: dict, origin: str) -> dict:
    team = await db.teams.find_one({"id": team_id, "is_public": {"$ne": False}}, {"_id": 0})
    if not team:
        raise HTTPException(404, "SEO-Vorschau nicht gefunden.")
    title = team.get("name") or team.get("tag") or "Team"
    # Teilen (#1154): das Banner zuerst - es füllt die breite Vorschau in WhatsApp und Discord -, sonst das Logo.
    image = absolute_url(team.get("banner_url") or team.get("logo_url") or base["image"], origin)
    canonical = f"{origin}/teams/{team.get('id') or team_id}"
    member_count = team.get("member_count")
    meta = {
        **base,
        "title": f"{title} · Team · {base['site_name']}",
        "description": seo_description(
            team.get("description") or f"Teamprofil von {title}.",
            prefix="Teamprofil",
            details=[team.get("tag"), f"{member_count} Mitglieder" if isinstance(member_count, int) and member_count > 0 else None],
        ),
        "image": image,
        "url": canonical,
        "canonical": canonical,
        "type": "profile",
    }
    meta["json_ld"] = {
        "@context": "https://schema.org",
        "@type": "SportsTeam",
        "name": title,
        "description": meta["description"],
        "url": meta["canonical"],
        "image": image,
        "memberOf": {"@type": "Organization", "name": base["site_name"], "url": origin},
    }
    from services import league_guests

    if league_guests.is_confirmed(team):
        # Gastteam (#1665): spielt als Gast, gehört nicht zum Verein - die Vorschau nennt ihn nicht als Verband des Teams.
        meta["json_ld"].pop("memberOf")
    return add_breadcrumbs(meta, origin, [("Teams", "/teams")], title)


async def member_profile_meta(db, slug: str, base: dict, origin: str) -> dict:
    profile, _ = await find_by_slug_or_history(db.club_member_profiles, slug, {"_id": 0})
    if not profile or profile.get("is_active") is False:
        raise HTTPException(404, "SEO-Vorschau nicht gefunden.")
    image = absolute_url(profile.get("photo_url") or profile.get("cover_url") or profile.get("avatar_url") or profile.get("banner_url") or base["image"], origin)
    canonical = f"{origin}/members/{profile.get('slug') or slug}"
    label = profile.get("display_name") or profile.get("gamertag") or "Vereinsmitglied"
    meta = {
        **base,
        "title": f"{label} · {base['site_name']}",
        "description": seo_description(
            profile.get("bio") or f"{label} ist Vereinsmitglied bei THE LION SQUAD - eSPORTS.",
            prefix="Vereinsmitglied",
            details=[profile.get("role_title"), profile.get("gamertag")],
        ),
        "image": image,
        "url": canonical,
        "canonical": canonical,
        "type": "profile",
    }
    meta["json_ld"] = webpage_json_ld(meta)
    return add_breadcrumbs(meta, origin, [("Vereinsmitglieder", "/members")], label)


async def user_profile_meta(db, username: str, base: dict, origin: str) -> dict:
    if not can_be_a_username(username):
        raise HTTPException(404, "SEO-Vorschau nicht gefunden.")
    # Wie das Profil selbst (#2700, ``usernames.username_owner_id``): ein in den letzten 90 Tagen geänderter Name führt weiter.
    owner_id = await username_owner_id(db, username, VISIBLE_PROFILE)
    user = await db.users.find_one({"id": owner_id}, private_projection("email")) if owner_id else None
    if not user:
        raise HTTPException(404, "SEO-Vorschau nicht gefunden.")
    label = user.get("display_name") or user.get("username")
    image = absolute_url(user.get("avatar_url") or user.get("banner_url") or base["image"], origin)
    canonical = f"{origin}{profile_path(user.get('username') or username)}"
    # Vorschau für Suchmaschinen und Link-Karten (#2118): Plattform und Spiele nur mit der Stufe „öffentlich“.
    from routes.user_routes import _field_visible
    platform = user.get("main_platform") if _field_visible(user, "main_platform", True) else None
    games = (user.get("favorite_games") or []) if _field_visible(user, "favorite_games", True) else []
    meta = {
        **base,
        "title": f"{label} · Community · {base['site_name']}",
        "description": seo_description(
            user.get("bio") or f"Community-Profil von {label}.",
            prefix="Community-Profil",
            details=[platform, ", ".join(games)],
        ),
        "image": image,
        "type": "profile",
    }
    meta["url"] = canonical
    meta["canonical"] = canonical
    meta["robots"] = "noindex, follow"
    meta["json_ld"] = webpage_json_ld(meta)
    return add_breadcrumbs(meta, origin, [("Community-Spieler", "/players")], label)


async def achievement_share_meta(db, award_id: str, base: dict, origin: str) -> dict:
    """Erfolge II (#619): die Teilen-Seite einer Vergabe - Discord und Co. bekommen die gezeichnete Karte."""
    from services.achievement_share import share_payload
    payload = await share_payload(db, award_id)
    if not payload:
        raise HTTPException(404, "SEO-Vorschau nicht gefunden.")
    person = payload["user"]["display_name"]
    canonical = f"{origin}{payload['path']}"
    meta = {
        **base,
        "title": f"{payload['name']} · {payload['material_name']} · {person} · {base['site_name']}",
        "description": seo_description(
            payload.get("description") or f"{person} hat {payload['name']} freigeschaltet.",
            prefix=f"{person} hat {payload['name']} ({payload['material_name']}) freigeschaltet",
            details=[payload.get("group_name"), f"+{payload.get('points')} Punkte"],
        ),
        "image": f"{origin}{payload['image_path']}",
        "type": "article",
    }
    meta["url"] = canonical
    meta["canonical"] = canonical
    meta["robots"] = "noindex, follow"
    meta["json_ld"] = webpage_json_ld(meta)
    return add_breadcrumbs(meta, origin, [("Achievements", "/achievements")], payload["name"])


async def result_share_meta(db, tournament: str, username: str, base: dict, origin: str) -> dict:
    """Ergebnis teilen (#1194): die Teilen-Seite eines Turnier-Ergebnisses - die Vorschau ist das breite Bild."""
    from services.result_share import headline, share_payload, share_text
    payload = await share_payload(db, tournament, username)
    if not payload:
        raise HTTPException(404, "SEO-Vorschau nicht gefunden.")
    canonical = f"{origin}{payload['path']}"
    person = payload.get("team_name") or payload["user"]["display_name"]
    meta = {
        **base,
        "title": f"{headline(payload)} · {person} · {base['site_name']}",
        "description": seo_description(
            share_text(payload),
            prefix=f"{person}: {headline(payload)}",
            details=[payload.get("event_name"), payload.get("date"), " · ".join(payload.get("chips") or [])[:160] or None],
        ),
        "image": f"{origin}{payload['image_paths']['wide']}",
        "type": "article",
    }
    meta["url"] = canonical
    meta["canonical"] = canonical
    meta["robots"] = "noindex, follow"
    meta["json_ld"] = webpage_json_ld(meta)
    return add_breadcrumbs(meta, origin, [("Turniere", "/tournaments"), (payload["tournament"]["title"], f"/tournaments/{payload['tournament']['slug']}")], "Ergebnis")


async def reference_meta(db, rid: str, base: dict, origin: str) -> dict:
    item = await db.references.find_one(
        {"id": rid, "is_active": {"$ne": False}, "$or": [{"visibility": "public"}, {"visibility": {"$exists": False}}, {"visibility": None}]},
        {"_id": 0},
    )
    if not item:
        raise HTTPException(404, "SEO-Vorschau nicht gefunden.")
    title = reference_title(item)
    game = reference_game_label(item)
    description = seo_description(
        item.get("description") or item.get("highlights") or title,
        prefix="eSports Referenz",
        details=[
            game,
            placement_label(item),
            format_date_label(item.get("start_date")),
        ],
    )
    game_data = item.get("game") if isinstance(item.get("game"), dict) else {}
    image = absolute_url(game_data.get("logo_url") or base["image"], origin)
    canonical = f"{origin}/references/{item.get('id') or rid}"
    meta = {
        **base,
        "title": f"{title} · Referenz · {base['site_name']}",
        "description": description,
        "image": image,
        "url": canonical,
        "canonical": canonical,
        "type": "article",
    }
    meta["json_ld"] = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": title,
        "description": description,
        "image": [image],
        "url": canonical,
        "publisher": {"@type": "Organization", "name": base["site_name"], "url": origin},
        "about": game,
    }
    return add_breadcrumbs(meta, origin, [("Referenzen", "/references")], title)


async def reference_series_meta(db, lineage_slug: str, season_slug: str, base: dict, origin: str) -> dict:
    """Serienseite (#1745): Titel und Veranstalter, nie Namen aus der Tabelle; nicht indexiert (Entscheidung 2)."""
    from routes.reference_round_routes import SeriesMoved, visible_series
    try:
        lineage, series = await visible_series(db, None, lineage_slug, season_slug)
    except SeriesMoved as moved:  # #2025: eine umgewandelte Team-Liga-Saison zeigt ihre Referenz
        return await reference_meta(db, moved.reference_id, base, origin)
    except HTTPException:
        raise HTTPException(404, "SEO-Vorschau nicht gefunden.") from None
    season = " · ".join(str(part) for part in (series.get("season"), series.get("tier")) if part)
    title = series.get("title") or " ".join(part for part in (lineage.get("title"), season) if part)
    path = f"/references/series/{lineage.get('slug') or lineage_slug}/{series.get('season_slug') or season_slug}"
    canonical = f"{origin}{path}"
    meta = {
        **base,
        "title": f"{title} · Serie · {base['site_name']}",
        "description": seo_description(
            series.get("description") or lineage.get("description") or title,
            prefix="Serie",
            details=[lineage.get("organizer"), lineage.get("game_name")],
        ),
        "url": canonical,
        "canonical": canonical,
        "robots": "noindex, follow",
        "type": "website",
        **_series_logo_image(lineage, series, origin),
    }
    meta["json_ld"] = webpage_json_ld(meta)
    return add_breadcrumbs(meta, origin, [("Referenzen", "/references")], title)


def _series_logo_image(lineage: dict, series: dict, origin: str) -> dict:
    """Teilen-Karte von Serie und Runde (#2014): das Logo der Saison bzw. Spur als Bild - ohne Logo das der Seite."""
    from services.series_logo import effective

    logo = effective(lineage, series)
    return {"image": absolute_url(logo, origin)} if logo else {}


async def reference_round_meta(db, lineage_slug: str, season_slug: str, number: str, base: dict, origin: str) -> dict:
    """Runde einer Rennliga (#1950): Kürzel, Ort und Läufe für die Teilen-Karte - nie Namen; nicht indexiert wie die
    Serienseite. Als Teilen-Bild gilt (wie bei der Serienseite) das Logo der Saison bzw. Spur (#2014), ohne Logo das
    Bild der Seite."""
    from routes.reference_round_routes import SeriesMoved, _calendar, visible_series
    from services.round_page import group_rounds
    try:
        lineage, series = await visible_series(db, None, lineage_slug, season_slug)
        wanted = int(number)
    except SeriesMoved as moved:  # #2025: eine umgewandelte Team-Liga-Saison zeigt ihre Referenz
        return await reference_meta(db, moved.reference_id, base, origin)
    except (HTTPException, ValueError):
        raise HTTPException(404, "SEO-Vorschau nicht gefunden.") from None
    rounds = group_rounds((await _calendar(db, series["id"]))["rounds"]).get(wanted)
    if lineage.get("kind") != "racing" or not rounds:
        raise HTTPException(404, "SEO-Vorschau nicht gefunden.")
    season = " · ".join(str(part) for part in (series.get("season"), series.get("tier")) if part)
    series_title = series.get("title") or " ".join(part for part in (lineage.get("title"), season) if part)
    place = next((item.get("title") or item.get("venue") for item in rounds if item.get("title") or item.get("venue")),
                 None)
    label = " · ".join(part for part in (rounds[0].get("code") or f"Runde {wanted}", place) if part)
    sessions = " · ".join(dict.fromkeys(item.get("session") or "Rennen" for item in rounds))
    series_path = f"/references/series/{lineage.get('slug') or lineage_slug}/{series.get('season_slug') or season_slug}"
    canonical = f"{origin}{series_path}/runde/{wanted}"
    meta = {
        **base,
        "title": f"{label} · {series_title} · {base['site_name']}",
        "description": seo_description(f"Ergebnisse {label}: {sessions}", prefix=series_title,
                                       details=[lineage.get("organizer"), lineage.get("game_name")]),
        "url": canonical,
        "canonical": canonical,
        "robots": "noindex, follow",
        "type": "website",
        **_series_logo_image(lineage, series, origin),
    }
    meta["json_ld"] = webpage_json_ld(meta)
    return add_breadcrumbs(meta, origin, [("Referenzen", "/references"), (series_title, series_path)], label)


def static_page_meta(slug: str, base: dict) -> dict | None:
    labels = {
        "esports": ("eSports", "Alle eSports-Aktivitäten von THE LION SQUAD - eSPORTS: Turniere, Fast-Lap-Challenges, Jahreswertung, Live-Brackets und Leaderboards."),
        "news": ("News", "Aktuelle News, Ergebnisse, Ankündigungen, Events und Turnier-Updates von THE LION SQUAD - eSPORTS aus Tirol."),
        "events": ("Events", "Gaming Events, Vereinsabende, LAN-Partys, Messen und öffentliche Termine von THE LION SQUAD - eSPORTS in Tirol."),
        "liga": ("Liga", "Die Ligen von THE LION SQUAD - eSPORTS: Seasons, Staffeln, Tabellen, Spielpläne und Ergebnisse je Spieltag."),
        "tournaments": ("eSports Turniere", "Aktuelle eSports Turniere von THE LION SQUAD - eSPORTS: Anmeldung, Check-in, Brackets, Spielpläne und Ranglisten für Gaming Events in Tirol."),
        "fastlap": ("F1 Fast Lap Challenges", "F1 und Racing Fast-Lap-Challenges von THE LION SQUAD - eSPORTS mit Live-Ranglisten, Strecken, Zeiten und Gesamtwertung."),
        "f1": ("F1 Fast Lap Challenges", "Formel-1-Fast-Lap-Challenges, aktuelle Strecken, Bestenlisten und Racing Events von THE LION SQUAD - eSPORTS."),
        "references": ("Referenzen", "Externe Turniere, Ligen, Platzierungen, Podien und Erfolge von THE LION SQUAD - eSPORTS."),
        "teams": ("Teams & Clans", "Teams, Co-Teams und Clans der Gaming Community von THE LION SQUAD - eSPORTS: Profile, Mitglieder, Beitrittscodes und eSports Organisation."),
        "players": ("Community-Spieler", "Öffentliche Spielerprofile, Community-Mitglieder und aktive eSports-Profile von THE LION SQUAD - eSPORTS."),
        "members": ("Vereinsmitglieder", "Offizielle Vereinsmitglieder von THE LION SQUAD - eSPORTS: Gaming Profile, Rollen, Teams und Community aus Tirol."),
        "membership": ("Mitgliedschaft", "Mitglied werden bei THE LION SQUAD - eSPORTS: eSports Verein, Gaming Community, Mitgliederbereich, Events, Turniere und Vorteile in Tirol."),
        "membership/join": ("Mitglied werden", "Mitglied werden bei THE LION SQUAD - eSPORTS: eSports Verein, Gaming Community, Mitgliederbereich, Events, Turniere und Vorteile in Tirol."),
        "membership/apply": ("Mitgliedschaft beantragen", "Online Mitgliedschaft bei THE LION SQUAD - eSPORTS beantragen und Teil der Gaming Community in Tirol werden."),
        "community": ("Gaming Community", "Community, Teams, Spielerprofile und Vereinsmitglieder von THE LION SQUAD - eSPORTS aus Tirol."),
        "servers": ("Community Server", "Öffentliche und geschützte Community-Gameserver von THE LION SQUAD - eSPORTS für Gaming, Training und Vereinsmitglieder."),
        "sponsors": ("Sponsoren", "Sponsoren, Hauptsponsoren und Unterstützer von THE LION SQUAD - eSPORTS, Turnieren, Events und Vereinsarbeit in Tirol."),
        "partners": ("Partner", "Partner, Vereine, Veranstalter und Communitys im Netzwerk von THE LION SQUAD - eSPORTS aus Tirol."),
        "gallery": ("Galerie", "Fotos und Eindrücke von THE LION SQUAD - eSPORTS: Turniere, LAN-Partys, Events und Gaming Community in Tirol."),
        "galerie": ("Galerie", "Fotos und Eindrücke von THE LION SQUAD - eSPORTS: Turniere, LAN-Partys, Events und Gaming Community in Tirol."),
        "about": ("eSports Verein in Tirol", "THE LION SQUAD - eSPORTS ist ein österreichischer eSports und Gaming Verein aus Tirol mit Community, Events, Turnieren und echtem Zusammenhalt."),
        "board": ("Vorstand", "Vorstand, Ansprechpartner und Vereinsverantwortliche von THE LION SQUAD - eSPORTS in Tirol."),
        "values": ("Werte & Ziele", "Fairplay, Zusammenhalt, Gaming-Kultur und Vereinsziele von THE LION SQUAD - eSPORTS."),
        "contact": ("Kontakt", "Kontakt zu THE LION SQUAD - eSPORTS für Mitgliedschaft, Turniere, Events, Sponsoring, Kooperationen und Gaming-Anfragen in Tirol."),
        "privacy": ("Datenschutz", "Datenschutzerklärung von THE LION SQUAD - eSPORTS mit Informationen zu Cookies, Diensten und Rechten."),
        "imprint": ("Impressum", "Impressum, Vereinsangaben, Kontaktinformationen und rechtliche Hinweise von THE LION SQUAD - eSPORTS."),
        "terms": ("Nutzungsbedingungen", "Nutzungsbedingungen für Konten, Community-Funktionen und Wettbewerbe von THE LION SQUAD - eSPORTS."),
    }
    item = labels.get(slug)
    if not item:
        return None
    title, description = item
    breadcrumb_label = "Verein" if slug == "about" else title
    meta = {**base, "title": f"{title} · {base['site_name']}", "description": description, "breadcrumb_label": breadcrumb_label}
    if slug in {"membership/apply", "players", "privacy", "imprint", "terms"}:
        meta["robots"] = "noindex, follow"
    meta["json_ld"] = webpage_json_ld(meta)
    if slug in {"about", "membership", "membership/join", "contact"}:
        meta["json_ld"] = json_ld_graph(meta["json_ld"], organization_json_ld(base))
    return meta


def json_ld_script_content(data: dict) -> str:
    return (
        json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        .replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("</", "<\\/")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def render_preview_html(meta: dict) -> str:
    title = escape(str(meta["title"]), quote=True)
    description = escape(str(meta["description"]), quote=True)
    image = escape(str(meta["image"]), quote=True)
    favicon = escape(str(meta.get("favicon") or ""), quote=True)
    favicon_light = escape(str(meta.get("favicon_light") or ""), quote=True)
    favicon_dark = escape(str(meta.get("favicon_dark") or ""), quote=True)
    favicon_parts = []
    if favicon_light and favicon_light != favicon:
        favicon_parts.append(f'<link rel="icon" href="{favicon_light}" media="(prefers-color-scheme: light)" />')
    if favicon_dark and favicon_dark != favicon_light:
        favicon_parts.append(f'<link rel="icon" href="{favicon_dark}" media="(prefers-color-scheme: dark)" />')
    if favicon:
        favicon_parts.append(f'<link rel="icon" href="{favicon}" />')
        favicon_parts.append(f'<link rel="apple-touch-icon" href="{favicon}" />')
    favicon_links = "\n    ".join(favicon_parts)
    url = escape(str(meta["url"]), quote=True)
    canonical = escape(str(meta["canonical"]), quote=True)
    site_name = escape(str(meta["site_name"]), quote=True)
    type_ = escape(str(meta.get("type") or "website"), quote=True)
    locale = escape(str(meta.get("locale") or "de_AT"), quote=True)
    robots = escape(str(meta.get("robots") or "index, follow"), quote=True)
    json_ld = json_ld_script_content(meta.get("json_ld") or webpage_json_ld(meta))
    optional = []
    image_type = image_mime_type(meta.get("image"))
    if image_type:
        optional.append(f'<meta property="og:image:type" content="{escape(image_type, quote=True)}" />')
    size = image_size(meta.get("image"), meta.get("canonical"))
    if size:
        optional.append(f'<meta property="og:image:width" content="{size[0]}" />')
        optional.append(f'<meta property="og:image:height" content="{size[1]}" />')
    if meta.get("published_time"):
        optional.append(f'<meta property="article:published_time" content="{escape(str(meta["published_time"]), quote=True)}" />')
    if meta.get("modified_time"):
        optional.append(f'<meta property="article:modified_time" content="{escape(str(meta["modified_time"]), quote=True)}" />')
    if meta.get("google_site_verification"):
        optional.append(f'<meta name="google-site-verification" content="{escape(str(meta["google_site_verification"]), quote=True)}" />')
    if meta.get("msvalidate_01"):
        optional.append(f'<meta name="msvalidate.01" content="{escape(str(meta["msvalidate_01"]), quote=True)}" />')
    body = meta.get("body_html") or f"<h1>{title}</h1>\n      <p>{description}</p>"
    return f"""<!doctype html>
<html lang="de">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>{title}</title>
    {favicon_links}
    <link rel="canonical" href="{canonical}" />
    <meta name="description" content="{description}" />
    <meta name="robots" content="{robots}" />
    <meta property="og:type" content="{type_}" />
    <meta property="og:locale" content="{locale}" />
    <meta property="og:site_name" content="{site_name}" />
    <meta property="og:title" content="{title}" />
    <meta property="og:description" content="{description}" />
    <meta property="og:url" content="{url}" />
    <meta property="og:image" content="{image}" />
    <meta property="og:image:secure_url" content="{image}" />
    <meta property="og:image:alt" content="{title}" />
    <meta name="twitter:card" content="summary_large_image" />
    <meta name="twitter:title" content="{title}" />
    <meta name="twitter:description" content="{description}" />
    <meta name="twitter:image" content="{image}" />
    <meta name="twitter:image:alt" content="{title}" />
    {"".join(optional)}
    <script type="application/ld+json">{json_ld}</script>
  </head>
  <body>
    <main>
      {body}
      <p><a href="{canonical}">Seite öffnen</a></p>
    </main>
  </body>
</html>"""


def normalize_path(raw_path: str) -> str:
    parsed = urlparse(raw_path or "/")
    path = parsed.path or "/"
    if not path.startswith("/"):
        path = "/" + path
    return path.rstrip("/") or "/"


def configured_origin(branding: dict) -> str:
    """Die eingestellte Adresse der Website (Domain in den Grunddaten, sonst ``PUBLIC_URL``/``FRONTEND_URL``) - leer ohne."""
    configured = (branding.get("domain") or os.environ.get("PUBLIC_URL") or os.environ.get("FRONTEND_URL") or "").strip().rstrip("/")
    if configured:
        return configured if configured.startswith(("http://", "https://")) else f"https://{configured}"
    return ""


def public_origin(request: Request, branding: dict) -> str:
    return configured_origin(branding) or str(request.base_url).rstrip("/")


def absolute_url(value: str | None, origin: str) -> str:
    """Volle Adresse für Teilen-Karten und strukturierte Daten. Ein hochgeladenes SVG-Logo kommt als seine
    PNG-Fassung (#1952) - Vorschauen in Messengern und Suchmaschinen zeigen kein SVG."""
    raw = str(value or "").strip()
    if not raw:
        raw = "/assets/brand/tls-mascot.png"
    if raw.startswith(("http://", "https://")):
        return raster_url(raw)
    if raw.startswith("uploads/"):
        raw = f"/api/static/{raw}"
    elif raw.startswith("static/uploads/"):
        raw = f"/api/{raw}"
    elif raw.startswith("api/static/"):
        raw = f"/{raw}"
    elif not raw.startswith("/"):
        raw = f"/{raw}"
    return raster_url(f"{origin}{raw}")


def image_mime_type(value: str | None) -> str:
    ext = os.path.splitext(urlparse(str(value or "")).path.lower())[1]
    return {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".gif": "image/gif",
    }.get(ext, "")


_OWN_IMAGE = re.compile(r"/api/static/uploads/([A-Za-z0-9][A-Za-z0-9_.-]{0,150}\.(?:png|jpe?g|webp|gif))")


def image_size(value: str | None, canonical: str | None) -> tuple[int, int] | None:
    """Breite und Höhe des Vorschaubilds für ``og:image:width/height`` (#1688) - damit Messenger die große Karte
    schon beim ersten Teilen zeigen. Nur eigene Bilder: das Standardbild und Uploads auf derselben Adresse;
    fremde oder unlesbare Bilder bekommen keine Angabe statt einer geratenen."""
    parsed = urlparse(str(value or ""))
    if canonical and parsed.netloc and parsed.netloc != urlparse(canonical).netloc:
        return None
    if parsed.path == DEFAULT_SHARE_IMAGE:
        return DEFAULT_SHARE_IMAGE_SIZE
    match = _OWN_IMAGE.fullmatch(parsed.path)
    if not match:
        return None
    from PIL import Image

    from storage import PUBLIC_UPLOAD_DIR

    base = os.path.realpath(PUBLIC_UPLOAD_DIR)
    candidate = os.path.realpath(os.path.join(base, match.group(1)))
    if not candidate.startswith(base + os.sep) or not os.path.isfile(candidate):
        return None
    try:
        with Image.open(candidate) as image:  # liest nur den Kopf der Datei
            width, height = image.size
    except (OSError, ValueError, Image.DecompressionBombError):
        return None
    return (width, height) if width > 0 and height > 0 else None


def clean_text(value: str | None, max_len: int = 180) -> str:
    text = HTML_RE.sub(" ", str(value or ""))
    text = MARKDOWN_RE.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return "THE LION SQUAD - eSPORTS"
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def seo_description(value: str | None, prefix: str | None = None, details: list[object] | None = None, max_len: int = 180) -> str:
    main = clean_text(value, max_len=max_len)
    detail_text = " · ".join(unique_text_parts(details or []))
    prefix_text = clean_optional_text(prefix, max_len=80)
    lead = " · ".join(part for part in [prefix_text, detail_text] if part)
    if not lead:
        return main
    candidate = f"{lead}: {main}" if main else lead
    if len(candidate) <= max_len:
        return candidate
    if main and len(lead) + 2 < max_len:
        return clean_text(candidate, max_len=max_len)
    return clean_text(main, max_len=max_len)


def unique_text_parts(values: list[object]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for value in values:
        text = clean_optional_text(value, max_len=80)
        if not text or text in {"0", "None"}:
            continue
        key = text.lower()
        if key not in seen:
            seen.add(key)
            out.append(text)
    return out


def clean_optional_text(value: object, max_len: int = 180) -> str:
    text = HTML_RE.sub(" ", str(value or ""))
    text = MARKDOWN_RE.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return ""
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def parse_dt(value) -> datetime | None:
    """Ein gespeicherter Zeitpunkt in UTC - ohne Zone gilt die Wiener Uhr (#1568, ``date_text.as_utc``)."""
    return as_utc(value)


def format_date_label(value) -> str:
    """„Sa 23. Mai“ in Wiener Zeit (#1307) - fest, Vorschauen liest man später. Bisher rechnete die Vorschau in der Zone
    des Servers (UTC, ein Termin um 00:30 stand am Vortag) und schrieb „Januar“."""
    from services.date_text import format_moment

    dt = parse_dt(value)
    return format_moment(dt, time=False) if dt else ""


def tournament_game_label(tournament: dict) -> str:
    game = tournament.get("game_name") or tournament.get("game_title") or tournament.get("game")
    if isinstance(game, dict):
        return game.get("name") or game.get("title") or ""
    return str(game or "").strip()


def participant_label(item: dict) -> str:
    value = item.get("participant_count") or item.get("registration_count") or item.get("registrations_count")
    if isinstance(value, int) and value > 0:
        return f"{value} Teilnehmer"
    max_players = item.get("max_participants") or item.get("max_players")
    if isinstance(max_players, int) and max_players > 0:
        return f"bis {max_players} Teilnehmer"
    return ""


def track_label(challenge: dict) -> str:
    count = challenge.get("track_count")
    if isinstance(count, int) and count > 0:
        return f"{count} Strecken"
    tracks = challenge.get("tracks")
    if isinstance(tracks, list) and tracks:
        return f"{len(tracks)} Strecken"
    return ""


def reference_title(item: dict) -> str:
    raw = clean_optional_text(item.get("title"), max_len=120)
    if not raw:
        return "Referenz"
    while raw.startswith("[") and "]" in raw:
        raw = raw.split("]", 1)[1].strip()
    parts = [part.strip() for part in raw.split("|") if part.strip()]
    if len(parts) >= 3:
        return " | ".join(parts[2:])
    return raw


def reference_game_label(item: dict) -> str:
    game = item.get("game")
    if isinstance(game, dict):
        return game.get("display_name") or game.get("name") or game.get("short_name") or ""
    return item.get("game_name") or item.get("game_id") or ""


def placement_label(item: dict) -> str:
    placement = item.get("placement")
    if isinstance(placement, int) and placement > 0:
        return f"Platz {placement}"
    if isinstance(placement, str) and placement.strip():
        return f"Platz {placement.strip()}"
    medal = item.get("medal")
    if medal:
        return str(medal).capitalize()
    return ""


def is_public_visibility(item: dict) -> bool:
    return (item.get("visibility") or "public") == "public"


def is_published_now(item: dict) -> bool:
    value = item.get("published_at")
    if not value:
        return True
    dt = parse_dt(value)
    return True if dt is None else dt <= datetime.now(timezone.utc)


def website_json_ld(origin: str, name: str, description: str, image: str, logo: str | None = None, branding: dict | None = None) -> dict:
    branding = branding or {}
    same_as = [
        branding.get("discord_invite_url"),
        branding.get("whatsapp_channel_url"),
        branding.get("facebook_url"),
        branding.get("instagram_url"),
        branding.get("tiktok_url"),
        branding.get("youtube_url"),
    ]
    twitch = branding.get("twitch_channel")
    if twitch:
        same_as.append(twitch if str(twitch).startswith(("http://", "https://")) else f"https://www.twitch.tv/{str(twitch).lstrip('@')}")
    for social in branding.get("social_links") or []:
        if isinstance(social, dict) and social.get("enabled") is not False:
            same_as.append(social.get("url"))
    data = {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": name,
        "url": origin,
        "description": description,
        "image": image,
        "publisher": {
            "@type": "Organization",
            "name": name,
            "url": origin,
            "logo": {"@type": "ImageObject", "url": logo or image},
        },
        "potentialAction": {
            "@type": "SearchAction",
            "target": f"{origin}/news?q={{search_term_string}}",
            "query-input": "required name=search_term_string",
        },
    }
    cleaned = list(dict.fromkeys([url for url in same_as if url]))
    if cleaned:
        data["sameAs"] = cleaned
    return data


def organization_json_ld(meta: dict) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "SportsOrganization",
        "name": meta.get("site_name"),
        "url": origin_from_meta(meta),
        "logo": {"@type": "ImageObject", "url": meta.get("logo") or meta.get("image")},
        "image": meta.get("image"),
        "description": DEFAULT_SITE_DESCRIPTION,
        "sport": ["eSports", "Gaming"],
        "areaServed": {"@type": "AdministrativeArea", "name": "Tirol"},
    }


def image_object_json_ld(meta: dict) -> dict | None:
    image = meta.get("image")
    if not image:
        return None
    return {
        "@context": "https://schema.org",
        "@type": "ImageObject",
        "url": image,
        "contentUrl": image,
        "caption": title_without_site(meta),
        "representativeOfPage": True,
    }


def origin_from_meta(meta: dict) -> str:
    url = str(meta.get("canonical") or meta.get("url") or "").strip()
    if url.startswith(("http://", "https://")):
        return "/".join(url.split("/", 3)[:3])
    return url


def help_meta(slug: str, depth: int, base: dict, origin: str) -> dict:
    """FAQ (#2448, vorher Hilfe #2295): Übersicht und je Anleitung eine eigene Karte für Discord und WhatsApp; unbekannte
    Anleitungen 404. Alte Links auf /hilfe zeigen dieselbe Karte, kanonisch ist immer /faq. Groß/klein egal (F5)."""
    slug = (slug or "").lower()
    if not slug:
        canonical = f"{origin}{help_topics.HELP_PATH}"
        meta = {**base, "title": f"{help_topics.HELP_TITLE} · {base['site_name']}", "description": help_topics.HELP_DESCRIPTION,
                "url": canonical, "canonical": canonical}
        meta["json_ld"] = webpage_json_ld(meta)
        return add_breadcrumbs(meta, origin, current_label=help_topics.HELP_TITLE)
    topic = help_topics.HELP_TOPICS.get(slug)
    if not topic or depth > 2:
        raise HTTPException(404, "SEO-Vorschau nicht gefunden.")
    title, description = topic
    canonical = f"{origin}{help_topics.HELP_PATH}/{slug}"
    meta = {**base, "title": f"{title} · {help_topics.HELP_TITLE} · {base['site_name']}", "description": description, "url": canonical, "canonical": canonical}
    meta["json_ld"] = webpage_json_ld(meta)
    return add_breadcrumbs(meta, origin, [(help_topics.HELP_TITLE, help_topics.HELP_PATH)], title)


def add_breadcrumbs(meta: dict, origin: str, parents: list[tuple[str, str]] | None = None, current_label: str | None = None) -> dict:
    trail: list[tuple[str, str]] = [("Startseite", origin)]
    for label, href in parents or []:
        if label and href:
            url = breadcrumb_url(origin, href)
            if trail[-1][1] != url:
                trail.append((label, url))

    current_url = meta.get("canonical") or meta.get("url")
    if current_url and trail[-1][1] != current_url:
        trail.append(((current_label or title_without_site(meta)).strip() or "Seite", current_url))

    if len(trail) <= 1:
        return meta

    breadcrumb = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": index,
                "name": label,
                "item": url,
            }
            for index, (label, url) in enumerate(trail, start=1)
        ],
    }
    meta["breadcrumbs"] = [{"name": label, "url": url} for label, url in trail]
    image_object = image_object_json_ld(meta)
    meta["json_ld"] = json_ld_graph(
        meta.get("json_ld") or webpage_json_ld(meta),
        breadcrumb,
        image_object,
    )
    return meta


def breadcrumb_url(origin: str, href: str) -> str:
    raw = str(href or "").strip()
    if raw.startswith(("http://", "https://")):
        return raw.rstrip("/") or raw
    if not raw.startswith("/"):
        raw = f"/{raw}"
    if raw == "/":
        return origin
    return f"{origin}{raw.rstrip('/')}"


def title_without_site(meta: dict) -> str:
    title = str(meta.get("title") or "").strip()
    if not title:
        return "Seite"
    return title.rsplit(" · ", 1)[0].strip() or title


def json_ld_graph(*items: dict) -> dict:
    nodes = []
    for item in items:
        nodes.extend(json_ld_nodes(item))
    return {
        "@context": "https://schema.org",
        "@graph": nodes,
    }


def json_ld_nodes(data: dict | None) -> list[dict]:
    if not data:
        return []
    if isinstance(data.get("@graph"), list):
        raw_nodes = data.get("@graph") or []
    else:
        raw_nodes = [data]
    nodes = []
    for node in raw_nodes:
        if not isinstance(node, dict):
            continue
        clean = dict(node)
        clean.pop("@context", None)
        nodes.append(clean)
    return nodes


def webpage_json_ld(meta: dict) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "WebPage",
        "name": meta.get("title"),
        "description": meta.get("description"),
        "url": meta.get("canonical"),
        "image": meta.get("image"),
        "isPartOf": {"@type": "WebSite", "name": meta.get("site_name")},
    }
