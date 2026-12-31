"""Admin settings: email, SMTP, branding, socials, legal texts, banners, Discord and auth."""

from services.club_name import CLUB_NAME
from services.brand_colors import BRAND_INT, brand_or_default
from services import discord_relay
import logging
import os
from fastapi import Query, APIRouter, HTTPException, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from typing import Optional, List, Literal, Dict
from datetime import datetime, timezone
import httpx

from database import get_db
from auth import require_admin, require_club_admin, require_super, get_current_user, get_optional_user, require_area
from routes.tournament_common import require_lead_of
from services.public_site_settings import PUBLIC_LEGAL_SOURCE_FIELDS
from services.auth_settings import (
    is_google_client_id, load_auth_settings, parse_window_time, public_auth_settings, validate_event_window, validate_limit_updates,
)
from services.rate_limit import enforce_rate_limit
from services import brand_logos
from services.secret_store import decrypt_secret, encrypt_secret, secret_is_configured
from models import now_utc, new_id
from email_service import send_template
from services.date_text import as_utc

settings_router = APIRouter(prefix="/api/settings", tags=["settings"])

DEFAULT_SOCIAL_LINKS = [
    {"platform": "discord", "label": "Discord", "url": "https://discord.com/invite/thelionsquadesports", "enabled": True},
    {"platform": "whatsapp", "label": "WhatsApp Kanal", "url": "https://whatsapp.com/channel/0029VaaWufTGU3BNG6VOxo1I", "enabled": True},
    {"platform": "facebook", "label": "Facebook", "url": "https://www.facebook.com/thelionsquadesports", "enabled": True},
    {"platform": "instagram", "label": "Instagram", "url": "https://instagram.com/thelionsquadesports", "enabled": True},
    {"platform": "tiktok", "label": "TikTok", "url": "https://www.tiktok.com/@thelionsquadesports", "enabled": True},
    {"platform": "youtube", "label": "YouTube", "url": "https://www.youtube.com/@TheLionSquadeSports", "enabled": True},
    {"platform": "twitch", "label": "Twitch", "url": "https://www.twitch.tv/the_lion_squad_esports", "enabled": True},
]

# Countdown nur, wenn es bald so weit ist (#1264): Vorgabe 14 Tage; ab 61 Tagen steht ohnehin der Monat da.
COUNTDOWN_DAYS_DEFAULT = 14
COUNTDOWN_DAYS_MAX = 60


def public_countdown_days(value) -> int:
    """Die Schwelle für die Website - ein fehlender oder ungültiger Wert ist die Vorgabe."""
    if isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= COUNTDOWN_DAYS_MAX:
        return value
    return COUNTDOWN_DAYS_DEFAULT


SOCIAL_LEGACY_FIELDS = {
    "discord": "discord_invite_url",
    "whatsapp": "whatsapp_channel_url",
    "facebook": "facebook_url",
    "instagram": "instagram_url",
    "tiktok": "tiktok_url",
    "youtube": "youtube_url",
}


class EmailSettings(BaseModel):
    resend_api_key: Optional[str] = None
    clear_resend_api_key: Optional[bool] = None
    sender_name: Optional[str] = None
    sender_email: Optional[str] = None
    reply_to_email: Optional[str] = None
    enabled: bool = True


class SocialLinkSettings(BaseModel):
    platform: Optional[str] = None
    label: Optional[str] = None
    url: Optional[str] = None
    enabled: Optional[bool] = True


class BrandingSettings(BaseModel):
    club_name: Optional[str] = None
    tagline: Optional[str] = None
    site_title: Optional[str] = None
    site_description: Optional[str] = None
    primary_color: Optional[str] = None
    logo_url: Optional[str] = None
    logo_light_url: Optional[str] = None
    logo_dark_url: Optional[str] = None
    share_banner_url: Optional[str] = None
    mascot_url: Optional[str] = None
    qr_logo_url: Optional[str] = None
    favicon_url: Optional[str] = None
    favicon_light_url: Optional[str] = None
    favicon_dark_url: Optional[str] = None
    # Logo-Paar plus Maskottchen (#2073): optional „quer“ und „hoch“, dazu die Linienfarbe der Hell-Variante.
    logo_wide_url: Optional[str] = None
    logo_tall_url: Optional[str] = None
    logo_light_ink: Optional[str] = Field(None, max_length=9)
    domain: Optional[str] = None
    timezone: Optional[str] = None
    contact_email: Optional[str] = None
    imprint: Optional[str] = None
    privacy_policy: Optional[str] = None
    legal_name: Optional[str] = None
    legal_form: Optional[str] = None
    zvr_number: Optional[str] = None
    street_address: Optional[str] = None
    address_extra: Optional[str] = None
    postal_code: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    registered_seat: Optional[str] = None
    register_authority: Optional[str] = None
    representative_name: Optional[str] = None
    representative_role: Optional[str] = None
    content_responsible: Optional[str] = None
    phone: Optional[str] = None
    privacy_contact_email: Optional[str] = None
    hosting_provider: Optional[str] = None
    hosting_country: Optional[str] = None
    vat_number: Optional[str] = None
    tournament_terms_url: Optional[str] = None
    paid_tournaments_enabled: Optional[bool] = None
    # Vereinsdaten aus Dolibarr (#326): Name, ZVR, Behörde, Anschrift, Telefon und die vertretungsbefugte
    # Person kommen aus dem Vereinsmodul; von Hand gepflegte Werte bleiben Rückfall.
    legal_from_dolibarr: Optional[bool] = None
    # Kanäle aus Dolibarr (#326 Teil 4): Footer und Suchmaschinen nehmen die öffentlichen Kanäle des Vereins
    # aus dem Vereinsmodul; stehen dort keine, gilt die Liste von Hand.
    channels_from_dolibarr: Optional[bool] = None
    # Statuten öffentlich auf „Vorstand“ (#1252): an, solange nicht ausdrücklich aus (Wahl des Betreibers). Mit Dolibarr nur
    # die Fassung, die der Verein im Modul freigibt; ohne Dolibarr das Statuten-Dokument aus Verwaltung → Dokumente.
    statutes_public: Optional[bool] = None
    legal_extra: Optional[str] = None
    privacy_extra: Optional[str] = None
    terms_of_use: Optional[str] = None
    discord_invite_url: Optional[str] = None
    # Play-Store-Link (#425): leer, bis der Eintrag öffentlich ist - erst dann zeigt die Website den
    # offiziellen Badge (Googles Regel: nur mit Link zum erreichbaren Eintrag).
    play_store_url: Optional[str] = None
    # App-Store-Link (#1084): wie Google Play - leer, bis die LionsAPP für iOS öffentlich ist; bis dahin „bald im App Store“.
    app_store_url: Optional[str] = None
    # Countdown nur, wenn es bald so weit ist (#1264): ab so vielen Tagen vorher zählt die Website („in 13 Tagen“),
    # davor stehen Datum oder Monat. Leer heißt Vorgabe (COUNTDOWN_DAYS_DEFAULT).
    countdown_days: Optional[int] = Field(None, ge=1, le=COUNTDOWN_DAYS_MAX)
    twitch_channel: Optional[str] = None
    analytics_provider: Optional[Literal["", "google", "plausible"]] = None
    google_analytics_id: Optional[str] = None
    plausible_domain: Optional[str] = None
    google_site_verification: Optional[str] = None
    msvalidate_01: Optional[str] = None
    indexnow_key: Optional[str] = None
    whatsapp_channel_url: Optional[str] = None
    # Social channels (Phase X — full social presence)
    facebook_url: Optional[str] = None
    instagram_url: Optional[str] = None
    tiktok_url: Optional[str] = None
    youtube_url: Optional[str] = None
    social_links: Optional[List[SocialLinkSettings]] = None
    # Phase E — Twitch Helix credentials
    twitch_client_id: Optional[str] = None
    twitch_client_secret: Optional[str] = None
    clear_twitch_client_secret: Optional[bool] = None
    twitch_live_detection: Optional[bool] = None
    # Clips des Vereinskanals auf der Startseite (#579), Standard aus.
    twitch_clips_enabled: Optional[bool] = None
    # Plattform-Konten verknüpfen (#260): Discord-App und optionaler Steam-Schlüssel (Twitch nutzt die Helix-App).
    discord_client_id: Optional[str] = None
    discord_client_secret: Optional[str] = None
    clear_discord_client_secret: Optional[bool] = None
    steam_api_key: Optional[str] = None
    clear_steam_api_key: Optional[bool] = None
    # Weitere Plattformen zum Verknüpfen (#260 II): je App Client ID + Secret, Secret verschlüsselt.
    battlenet_client_id: Optional[str] = None
    battlenet_client_secret: Optional[str] = None
    clear_battlenet_client_secret: Optional[bool] = None
    x_client_id: Optional[str] = None
    x_client_secret: Optional[str] = None
    clear_x_client_secret: Optional[bool] = None
    youtube_client_id: Optional[str] = None
    youtube_client_secret: Optional[str] = None
    clear_youtube_client_secret: Optional[bool] = None
    tiktok_client_key: Optional[str] = None
    tiktok_client_secret: Optional[str] = None
    clear_tiktok_client_secret: Optional[bool] = None
    riot_client_id: Optional[str] = None
    riot_client_secret: Optional[str] = None
    clear_riot_client_secret: Optional[bool] = None
    xbox_client_id: Optional[str] = None
    xbox_client_secret: Optional[str] = None
    clear_xbox_client_secret: Optional[bool] = None
    epic_client_id: Optional[str] = None
    epic_client_secret: Optional[str] = None
    clear_epic_client_secret: Optional[bool] = None
    faceit_client_id: Optional[str] = None
    faceit_client_secret: Optional[str] = None
    clear_faceit_client_secret: Optional[bool] = None
    startgg_client_id: Optional[str] = None
    startgg_client_secret: Optional[str] = None
    clear_startgg_client_secret: Optional[bool] = None
    roblox_client_id: Optional[str] = None
    roblox_client_secret: Optional[str] = None
    clear_roblox_client_secret: Optional[bool] = None
    osu_client_id: Optional[str] = None
    osu_client_secret: Optional[str] = None
    clear_osu_client_secret: Optional[bool] = None
    github_client_id: Optional[str] = None
    github_client_secret: Optional[str] = None
    clear_github_client_secret: Optional[bool] = None
    kick_client_id: Optional[str] = None
    kick_client_secret: Optional[str] = None
    clear_kick_client_secret: Optional[bool] = None
    reddit_client_id: Optional[str] = None
    reddit_client_secret: Optional[str] = None
    clear_reddit_client_secret: Optional[bool] = None
    spotify_client_id: Optional[str] = None
    spotify_client_secret: Optional[str] = None
    clear_spotify_client_secret: Optional[bool] = None
    threads_client_id: Optional[str] = None
    threads_client_secret: Optional[str] = None
    clear_threads_client_secret: Optional[bool] = None
    facebook_client_id: Optional[str] = None
    facebook_client_secret: Optional[str] = None
    clear_facebook_client_secret: Optional[bool] = None
    linkedin_client_id: Optional[str] = None
    linkedin_client_secret: Optional[str] = None
    clear_linkedin_client_secret: Optional[bool] = None
    snapchat_client_id: Optional[str] = None
    snapchat_client_secret: Optional[str] = None
    clear_snapchat_client_secret: Optional[bool] = None
    pinterest_client_id: Optional[str] = None
    pinterest_client_secret: Optional[str] = None
    clear_pinterest_client_secret: Optional[bool] = None
    telegram_client_id: Optional[str] = None
    telegram_client_secret: Optional[str] = None
    clear_telegram_client_secret: Optional[bool] = None
    bungie_client_id: Optional[str] = None
    bungie_client_secret: Optional[str] = None
    clear_bungie_client_secret: Optional[bool] = None
    wargaming_application_id: Optional[str] = None
    bungie_api_key: Optional[str] = None
    clear_bungie_api_key: Optional[bool] = None
    disabled_platforms: Optional[list[str]] = None   # abgehakte Plattformen (#558): erscheinen nirgends
    site_banner_enabled: Optional[bool] = None
    site_banner_text: Optional[str] = None
    site_banner_tone: Optional[Literal["info", "live", "warning", "success"]] = None
    site_banner_mode: Optional[Literal["ticker", "static"]] = None
    site_banner_speed_seconds: Optional[int] = None
    site_banner_style: Optional[Literal["neon", "solid", "minimal"]] = None
    site_banner_position: Optional[Literal["below_nav", "bottom_fixed", "above_footer"]] = None
    site_banner_scope: Optional[Literal["all", "tournaments", "fastlap", "events", "news", "community", "servers", "members", "custom"]] = None
    site_banner_path: Optional[str] = None
    site_banner_audience: Optional[Literal["all", "logged_in", "members", "admins"]] = None
    site_banner_link_url: Optional[str] = None
    site_banner_link_label: Optional[str] = None
    site_banner_starts_at: Optional[str] = None
    site_banner_ends_at: Optional[str] = None


class TestEmailBody(BaseModel):
    to: EmailStr


class NewsletterTriggerBody(BaseModel):
    kind: Literal["news", "event"]
    id: str
    force: bool = False


class IndexNowSubmitBody(BaseModel):
    urls: Optional[List[str]] = None


BannerTone = Literal["info", "live", "warning", "success"]
BannerMode = Literal["ticker", "static"]
BannerStyle = Literal["neon", "solid", "minimal"]
BannerPosition = Literal["below_nav", "bottom_fixed", "above_footer"]
BannerScope = Literal["all", "tournaments", "fastlap", "events", "news", "community", "servers", "members", "custom"]
BannerAudience = Literal["all", "logged_in", "members", "admins"]
BannerTemplate = Literal["custom", "live", "maintenance", "event", "registration", "discord"]
BannerChannel = Literal["web", "app"]


class SiteBannerPayload(BaseModel):
    title: Optional[str] = None
    text: str
    enabled: bool = True
    priority: int = 50
    tone: BannerTone = "info"
    mode: BannerMode = "ticker"
    speed_seconds: int = 22
    style: BannerStyle = "neon"
    position: BannerPosition = "below_nav"
    scope: BannerScope = "all"
    path: Optional[str] = None
    audience: BannerAudience = "all"
    link_url: Optional[str] = None
    link_label: Optional[str] = None
    starts_at: Optional[str] = None
    ends_at: Optional[str] = None
    template: BannerTemplate = "custom"
    # Wo der Banner läuft (#245): Website, App oder beides. Bestehende Banner bleiben Website-only.
    channels: List[BannerChannel] = ["web"]


class SiteBannerPatch(BaseModel):
    title: Optional[str] = None
    text: Optional[str] = None
    enabled: Optional[bool] = None
    priority: Optional[int] = None
    tone: Optional[BannerTone] = None
    mode: Optional[BannerMode] = None
    speed_seconds: Optional[int] = None
    style: Optional[BannerStyle] = None
    position: Optional[BannerPosition] = None
    scope: Optional[BannerScope] = None
    path: Optional[str] = None
    audience: Optional[BannerAudience] = None
    link_url: Optional[str] = None
    link_label: Optional[str] = None
    starts_at: Optional[str] = None
    ends_at: Optional[str] = None
    template: Optional[BannerTemplate] = None
    channels: Optional[List[BannerChannel]] = None


class SiteBannerStatBody(BaseModel):
    banner_id: str = Field(min_length=1, max_length=160)


async def _newsletter_source(kind: str, source_id: str) -> dict:
    db = get_db()
    if kind == "news":
        item = await db.news_posts.find_one({"$or": [{"id": source_id}, {"slug": source_id}]}, {"_id": 0})
    elif kind == "event":
        item = await db.events.find_one({"$or": [{"id": source_id}, {"slug": source_id}]}, {"_id": 0})
    else:
        item = None
    if not item:
        raise HTTPException(404, "Newsletter-Quelle nicht gefunden.")
    return item


class DiscordSettings(BaseModel):
    enabled: bool = True
    # Ein Kanal je Zweck (#566): community, news, events, board, ops → Kanal-ID; "" entfernt den Kanal.
    # Der Bot schickt alles - Webhook-Adressen gibt es seit Discord III nicht mehr.
    channels: Optional[dict[str, str]] = None
    # Schalter je Ereignis; die Schlüssel stehen in discord_service.EVENTS.
    events: Optional[dict[str, bool]] = None
    # Routing-Regel je Ereignis mit Spielbezug (#627): Ereignis → Regel aus discord_routing.RULES.
    routing: Optional[dict[str, str]] = None
    # Spiel-Rolle anpingen je Ereignis mit Spielbezug (#629): Ereignis -> an oder aus.
    pings: Optional[dict[str, bool]] = None
    # Discord-Bot (#302): Token verschlüsselt (leer lassen = behalten), Schalter, Server, Rollennamen.
    bot_token: Optional[str] = None
    clear_bot_token: Optional[bool] = None
    bot_enabled: Optional[bool] = None
    bot_guild_id: Optional[str] = None
    bot_roles: Optional[dict[str, str]] = None
    bot_count_messages: Optional[bool] = None
    # Löwenrang als Rolle (#2233): zwölf Rang-Rollen am Hauptserver, Vorgabe aus - ohne Neustart des Bots.
    rank_roles: Optional[bool] = None
    # Live-Einbettungen (#569): je Art {enabled, channel_id}; die Nachrichten-IDs verwaltet der Server.
    embeds: Optional[dict[str, dict]] = None
    # Discord-Termine (#570): {enabled, internal}.
    scheduled_events: Optional[dict[str, bool]] = None
    # Willkommensnachricht (#574): {enabled, text}; leerer Text heißt Vorlage.
    welcome: Optional[dict] = None
    # Anmeldung über Discord (#885): {enabled}.
    registration: Optional[dict[str, bool]] = None


class YoutubeFeedSettings(BaseModel):
    """YouTube → News (#578): Abruf an/aus, gleich veröffentlichen oder Entwurf, Shorts, eigene Kanal-Adresse."""
    enabled: Optional[bool] = None
    publish: Optional[bool] = None
    include_shorts: Optional[bool] = None
    channel_url: Optional[str] = None


class SeasonConfigPayload(BaseModel):
    """Eine Saison (#632): an/aus, automatisch oder erzwungen (bis wann), Stärke, Kanäle, Texte."""
    enabled: Optional[bool] = None
    mode: Optional[Literal["auto", "force_on", "force_off"]] = None
    until: Optional[str] = None
    intensity: Optional[Literal["subtle", "normal", "full"]] = None
    channels: Optional[List[Literal["web", "app"]]] = None
    texts: Optional[Dict[str, str]] = None


class SeasonLocationPayload(BaseModel):
    """Vereinsort für Wetter und Sonnenzeiten (#666)."""
    lat: float
    lon: float
    name: Optional[str] = None


class SeasonsSettings(BaseModel):
    enabled: Optional[bool] = None
    seasons: Optional[Dict[str, SeasonConfigPayload]] = None
    location: Optional[SeasonLocationPayload] = None


class SeasonPreviewPayload(BaseModel):
    at: Optional[str] = None


class AmpSettings(BaseModel):
    base_url: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    clear_password: Optional[bool] = None
    enabled: bool = True


class AuthSettings(BaseModel):
    password_login_enabled: Optional[bool] = None
    registration_enabled: Optional[bool] = None
    google_login_enabled: Optional[bool] = None
    google_registration_enabled: Optional[bool] = None
    google_linking_enabled: Optional[bool] = None
    google_client_id: Optional[str] = None
    # Zwei-Faktor im Adminbereich Pflicht (an) oder nur empfohlen (aus, Vorgabe) - #2954, services/admin_mfa_policy.py.
    enforce_admin_mfa: Optional[bool] = None
    # Grenzen je Adresse (#1802); Schranken und Bedeutung stehen in services/auth_settings.py.
    login_ip_limit_per_minute: Optional[int] = None
    register_ip_limit_per_hour: Optional[int] = None
    event_login_ip_limit_per_minute: Optional[int] = None
    event_register_ip_limit_per_hour: Optional[int] = None
    event_limits_from: Optional[str] = Field(default=None, max_length=64)
    event_limits_until: Optional[str] = Field(default=None, max_length=64)


SETTING_AUDIT_SECRET_FIELDS = {"resend_api_key", "smtp_pass", "twitch_client_secret", "discord_client_secret", "steam_api_key",
                               "battlenet_client_secret", "x_client_secret", "youtube_client_secret", "tiktok_client_secret", "riot_client_secret", "xbox_client_secret", "epic_client_secret",
                               "faceit_client_secret", "startgg_client_secret", "roblox_client_secret", "osu_client_secret", "github_client_secret", "kick_client_secret", "reddit_client_secret", "spotify_client_secret",
                               "threads_client_secret", "facebook_client_secret", "linkedin_client_secret", "snapchat_client_secret", "pinterest_client_secret", "telegram_client_secret", "bungie_client_secret", "bungie_api_key"}
# Geheimnisse der Branding-Einstellungen: nie zurückgeben, nur „gespeichert“ melden (#260 dazu: Discord, Steam).
BRANDING_SECRET_FIELDS = ("twitch_client_secret", "discord_client_secret", "steam_api_key", "battlenet_client_secret", "x_client_secret", "youtube_client_secret", "tiktok_client_secret", "riot_client_secret", "xbox_client_secret", "epic_client_secret",
                           "faceit_client_secret", "startgg_client_secret", "roblox_client_secret", "osu_client_secret", "github_client_secret", "kick_client_secret", "reddit_client_secret", "spotify_client_secret",
                           "threads_client_secret", "facebook_client_secret", "linkedin_client_secret", "snapchat_client_secret", "pinterest_client_secret", "telegram_client_secret", "bungie_client_secret", "bungie_api_key")


def _hide_branding_secrets(settings: dict) -> dict:
    out = dict(settings or {})
    for field in BRANDING_SECRET_FIELDS:
        if secret_is_configured(out.get(field)):
            out[f"{field}_masked"] = "********"
        out.pop(field, None)
    return out


def _twitch_url(value: str | None) -> str:
    raw = str(value or "").strip()
    if not raw:
        return "https://www.twitch.tv/the_lion_squad_esports"
    if raw.startswith(("http://", "https://")):
        return raw
    return f"https://www.twitch.tv/{raw.lstrip('@')}"


def _normalize_social_link(item: dict) -> dict | None:
    platform = str(item.get("platform") or "").strip().lower()
    label = str(item.get("label") or platform or "Link").strip()
    url = str(item.get("url") or "").strip()
    if not url:
        return None
    return {
        "platform": platform or "custom",
        "label": label,
        "url": url,
        "enabled": item.get("enabled") is not False,
    }


def _social_links_from_branding(settings: dict) -> list[dict]:
    raw = settings.get("social_links")
    if isinstance(raw, list) and raw:
        links = [_normalize_social_link(item) for item in raw if isinstance(item, dict)]
        return [link for link in links if link]
    links = []
    for default in DEFAULT_SOCIAL_LINKS:
        item = dict(default)
        field = SOCIAL_LEGACY_FIELDS.get(item["platform"])
        if field:
            item["url"] = settings.get(field) or item["url"]
        elif item["platform"] == "twitch":
            item["url"] = _twitch_url(settings.get("twitch_channel"))
        normalized = _normalize_social_link(item)
        if normalized:
            links.append(normalized)
    return links


async def _public_social_links(db, b: dict) -> list[dict]:
    """Footer-Kanäle: aus Dolibarr, wenn der Schalter an ist und der Verein dort welche pflegt; sonst von Hand."""
    if b.get("channels_from_dolibarr"):
        from services import club_facts
        channels = club_facts.channels_public((await club_facts.snapshot(db)).get("organization"))
        if channels:
            return channels
    return _social_links_from_branding(b)


def _sync_legacy_social_fields(updates: dict) -> None:
    raw = updates.get("social_links")
    if not isinstance(raw, list):
        return
    normalized = [_normalize_social_link(item) for item in raw if isinstance(item, dict)]
    updates["social_links"] = [item for item in normalized if item]
    for item in updates["social_links"]:
        platform = item.get("platform")
        if platform in SOCIAL_LEGACY_FIELDS:
            updates[SOCIAL_LEGACY_FIELDS[platform]] = item.get("url") or ""
        elif platform == "twitch" and item.get("url"):
            updates["twitch_channel"] = item["url"]


def _normalize_setting_value(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return [_normalize_setting_value(v) for v in value]
    if isinstance(value, dict):
        return {k: _normalize_setting_value(v) for k, v in sorted(value.items())}
    return value


def _changed_setting_fields(current: dict | None, updates: dict, unset: dict | None = None) -> list[str]:
    current = current or {}
    changed = set()
    for key, value in updates.items():
        if key in {"id", "updated_at"}:
            continue
        if key in SETTING_AUDIT_SECRET_FIELDS:
            if value and _normalize_setting_value(current.get(key)) != _normalize_setting_value(value):
                changed.add(key)
            continue
        if _normalize_setting_value(current.get(key)) != _normalize_setting_value(value):
            changed.add(key)
    for key in (unset or {}):
        if _normalize_setting_value(current.get(key)) != "":
            changed.add(key)
    return sorted(changed)


async def _audit_settings_change(db, action: str, setting_id: str, actor_id: str, changed_fields: list[str]) -> None:
    if not changed_fields:
        return
    await db.audit_logs.insert_one({
        "id": new_id(),
        "action": action,
        "target_id": setting_id,
        "actor_id": actor_id,
        "data": {"changed_fields": changed_fields},
        "created_at": now_utc().isoformat(),
    })


def _parse_public_dt(value: str | None):
    """Ein gespeicherter Zeitpunkt in UTC - ohne Zone gilt die Wiener Uhr (#1568, ``date_text.as_utc``)."""
    return as_utc(value)


def _normalize_banner_link(value: str | None) -> str:
    link_url = str(value or "").strip()
    if link_url and not link_url.startswith(("http://", "https://", "/")):
        link_url = "https://" + link_url
    return link_url


def _banner_active(doc: dict, user: dict | None, member_view: bool = False) -> bool:
    if not doc.get("enabled", True):
        return False
    if not str(doc.get("text") or "").strip():
        return False
    now = now_utc()
    starts_at = _parse_public_dt(doc.get("starts_at"))
    ends_at = _parse_public_dt(doc.get("ends_at"))
    if starts_at and starts_at > now:
        return False
    if ends_at and ends_at < now:
        return False
    audience = doc.get("audience") or "all"
    # „Admins“ ist das Admin-Team samt Moderation (wie „Nur Admins“ im Profil) - eine Rolle mit Adminbereich wie dort
    # nur mit bestätigter Zwei-Faktor-Anmeldung (#1479); „Vereinsmitglieder“ folgt der Regel für Mitglieder-Inhalte
    # (services/visibility.py).
    from services.permissions import is_confirmed_admin_role

    admin_roles = {"moderator", "tournament_admin", "club_admin", "superadmin"}
    if audience == "all":
        return True
    if audience == "logged_in":
        return bool(user)
    if audience == "members":
        # ``member_view`` rechnet der Aufrufer einmal je Anfrage aus (Bereiche brauchen die Datenbank).
        return bool(user and member_view)
    if audience == "admins":
        return is_confirmed_admin_role(user, admin_roles)
    return False


def banner_channels(doc: dict) -> list[str]:
    """Wo ein Banner läuft (#245): gespeicherte Kanäle; ohne Angabe Website - automatische
    Banner (Wartung, Anmeldung offen, Check-in) laufen überall."""
    stored = [channel for channel in (doc.get("channels") or []) if channel in ("web", "app")]
    if stored:
        return sorted(set(stored), key=("web", "app").index)
    return ["web", "app"] if doc.get("source") == "auto" else ["web"]


def _public_banner_doc(doc: dict) -> dict:
    """Was Website und App von einem Banner bekommen - ohne Views und Klicks: die sieht nur die Verwaltung (#2352)."""
    return {
        "id": doc.get("id"),
        "enabled": bool(doc.get("enabled", True)),
        "title": doc.get("title") or "",
        "text": str(doc.get("text") or "").strip(),
        "tone": doc.get("tone") or "info",
        "mode": doc.get("mode") or "ticker",
        "speed_seconds": max(8, min(180, int(doc.get("speed_seconds") or 22))),
        "style": doc.get("style") or "neon",
        "position": doc.get("position") or "below_nav",
        "scope": doc.get("scope") or "all",
        "path": str(doc.get("path") or "").strip(),
        "audience": doc.get("audience") or "all",
        "link_url": _normalize_banner_link(doc.get("link_url")),
        "link_label": str(doc.get("link_label") or "").strip(),
        "priority": int(doc.get("priority") or 0),
        "template": doc.get("template") or "custom",
        "source": doc.get("source") or "manual",
        "channels": banner_channels(doc),
    }


def _admin_banner_doc(doc: dict, stats: dict | None = None) -> dict:
    """Der öffentliche Baustein plus Views und Klicks - nur für die Banner-Verwaltung (#931, #2352)."""
    return _public_banner_doc(doc) | {
        "stats": {
            "impressions": int((stats or {}).get("impressions") or doc.get("impressions") or 0),
            "clicks": int((stats or {}).get("clicks") or doc.get("clicks") or 0),
        },
    }


def _parse_dt_any(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    return _parse_public_dt(str(value))


def _iso_or_empty(value) -> str:
    if isinstance(value, datetime):
        return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).isoformat()
    return str(value or "")


def _auto_banner_ref(kind: str, source: dict, period_start, period_end) -> dict:
    """Woher ein automatischer Banner kommt (#2352): nur für die Verwaltung - ``_public_banner_doc`` gibt diese Felder
    nicht aus. Bewusst nicht ``starts_at``/``ends_at``: die prüft ``_banner_active``, und der Banner läuft am Status."""
    return {
        "ref_kind": kind,
        "ref_id": source.get("id") or "",
        "ref_title": source.get("title") or source.get("name") or "",
        "period_start": _iso_or_empty(period_start),
        "period_end": _iso_or_empty(period_end),
    }


# Vorlagen der automatischen Banner je Quelle (#2352): ``auto-<quelle>-<vorlage>-<id>``. Die Statistik bleibt in
# ``site_banner_stats``, auch wenn der Banner nicht mehr läuft.
AUTO_BANNER_TEMPLATES = ("registration", "event")
AUTO_BANNER_MANAGE_URLS = {
    "tournament": "/admin/tournaments/{id}?tab=edit",
    "fastlap": "/admin/f1/{id}",
    "server": "/admin/game-servers",
}


def _banner_stats_view(row: dict | None) -> dict:
    row = row or {}
    return {
        "impressions": int(row.get("impressions") or 0),
        "clicks": int(row.get("clicks") or 0),
        "last_impression_at": row.get("last_impression_at") or "",
        "last_click_at": row.get("last_click_at") or "",
    }


async def _auto_banner_stats_for(db, prefix: str, ref_id: str) -> dict:
    ids = {f"{prefix}-{template}-{ref_id}": template for template in AUTO_BANNER_TEMPLATES}
    rows = await db.site_banner_stats.find({"id": {"$in": list(ids)}}, {"_id": 0}).to_list(len(ids))
    by_id = {row["id"]: row for row in rows}
    items = [{"id": banner_id, "template": template, "stats": _banner_stats_view(by_id[banner_id])}
             for banner_id, template in ids.items() if banner_id in by_id]
    last_seen = max((item["stats"]["last_impression_at"] for item in items), default="")
    return {
        "items": items,
        "total": {
            "impressions": sum(item["stats"]["impressions"] for item in items),
            "clicks": sum(item["stats"]["clicks"] for item in items),
            "last_impression_at": last_seen,
        },
    }


# Zielgruppe der automatischen Banner (#2352): Sie folgt der Sichtbarkeit von Turnier, Challenge bzw. Server. „Nur
# intern“ und unbekannte Werte erzeugen keinen Banner.
AUTO_BANNER_AUDIENCE_BY_VISIBILITY = {"public": "all", "community": "logged_in", "members": "members"}


def _auto_banner_audience(visibility: str | None) -> str | None:
    return AUTO_BANNER_AUDIENCE_BY_VISIBILITY.get(visibility or "public")


# Schon in der Abfrage (#2352): Was keinen Banner bekommt, belegt keinen der wenigen Plätze (``to_list``). ``None``
# erfasst auch fehlende Felder - sie gelten als öffentlich.
AUTO_BANNER_VISIBILITY_QUERY = {"$in": [None, "", *AUTO_BANNER_AUDIENCE_BY_VISIBILITY]}


async def _auto_site_banners(db) -> list[dict]:
    now = now_utc()
    items: list[dict] = []
    servers = await db.game_servers.find(
        {"status": "maintenance", "site_banner_enabled": True, "is_active": {"$ne": False}, "visibility": AUTO_BANNER_VISIBILITY_QUERY},
        {"_id": 0, "id": 1, "name": 1, "maintenance_note": 1, "maintenance_until": 1, "visibility": 1},
    ).sort("sort_order", 1).to_list(3)
    for server in servers:
        audience = _auto_banner_audience(server.get("visibility"))
        if audience is None:
            continue
        until = server.get("maintenance_until")
        text = f"{server.get('name') or 'Server'} ist in Wartung"
        if server.get("maintenance_note"):
            text += f": {server['maintenance_note']}"
        if until:
            text += f" · bis {until}"
        items.append({
            "id": f"auto-server-maintenance-{server.get('id')}",
            "source": "auto",
            "template": "maintenance",
            "enabled": True,
            "priority": 80,
            "text": text,
            "tone": "warning",
            "mode": "ticker",
            "speed_seconds": 24,
            "style": "minimal",
            "position": "below_nav",
            "scope": "servers",
            "audience": audience,
            "link_url": "/servers",
            "link_label": "Server ansehen",
            **_auto_banner_ref("server", server, None, until),
        })

    tournaments = await db.tournaments.find(
        {"status": {"$in": ["registration_open", "check_in", "scheduled", "registration_closed"]}, "site_banner_enabled": True, "is_public": {"$ne": False},
         "visibility": AUTO_BANNER_VISIBILITY_QUERY},
        {"_id": 0, "id": 1, "slug": 1, "title": 1, "status": 1, "start_date": 1, "visibility": 1,
         "registration_open_from": 1, "registration_open_until": 1, "check_in_from": 1, "check_in_until": 1},
    ).sort("start_date", 1).to_list(10)
    for t in tournaments:
        audience = _auto_banner_audience(t.get("visibility"))
        if audience is None:
            continue
        start_dt = _parse_dt_any(t.get("start_date"))
        if t.get("status") == "check_in":
            text = f"Check-in offen: {t.get('title') or 'Turnier'}"
            template, tone, priority = "registration", "warning", 85
            period = (t.get("check_in_from"), t.get("check_in_until"))
        elif t.get("status") == "registration_open":
            text = f"Anmeldung offen: {t.get('title') or 'Turnier'}"
            template, tone, priority = "registration", "success", 75
            period = (t.get("registration_open_from"), t.get("registration_open_until"))
        elif start_dt and now <= start_dt and (start_dt - now).total_seconds() <= 24 * 3600:
            text = f"Turnier startet bald: {t.get('title') or 'Turnier'}"
            template, tone, priority = "event", "info", 70
            period = (None, t.get("start_date"))
        else:
            continue
        items.append({
            "id": f"auto-tournament-{template}-{t.get('id')}",
            "source": "auto",
            "template": template,
            "enabled": True,
            "priority": priority,
            "text": text,
            "tone": tone,
            "mode": "ticker",
            "speed_seconds": 24,
            "style": "neon",
            "position": "below_nav",
            "scope": "tournaments",
            "audience": audience,
            "link_url": f"/tournaments/{t.get('slug') or t.get('id')}",
            "link_label": "Zum Turnier",
            **_auto_banner_ref("tournament", t, *period),
        })

    fastlaps = await db.f1_challenges.find(
        {"status": {"$in": ["registration_open", "check_in", "scheduled", "registration_closed"]}, "site_banner_enabled": True,
         "visibility": AUTO_BANNER_VISIBILITY_QUERY},
        {"_id": 0, "id": 1, "slug": 1, "title": 1, "status": 1, "start_date": 1, "visibility": 1,
         "registration_open_from": 1, "registration_open_until": 1},
    ).sort("start_date", 1).to_list(10)
    for challenge in fastlaps:
        audience = _auto_banner_audience(challenge.get("visibility"))
        if audience is None:
            continue
        start_dt = _parse_dt_any(challenge.get("start_date"))
        if challenge.get("status") == "registration_open":
            text = f"Fast-Lap Einreichung offen: {challenge.get('title') or 'Challenge'}"
            template, tone, priority = "registration", "success", 75
            period = (challenge.get("registration_open_from"), challenge.get("registration_open_until"))
        elif start_dt and now <= start_dt and (start_dt - now).total_seconds() <= 24 * 3600:
            text = f"Fast-Lap startet bald: {challenge.get('title') or 'Challenge'}"
            template, tone, priority = "event", "info", 70
            period = (None, challenge.get("start_date"))
        else:
            continue
        items.append({
            "id": f"auto-fastlap-{template}-{challenge.get('id')}",
            "source": "auto",
            "template": template,
            "enabled": True,
            "priority": priority,
            "text": text,
            "tone": tone,
            "mode": "ticker",
            "speed_seconds": 24,
            "style": "neon",
            "position": "below_nav",
            "scope": "fastlap",
            "audience": audience,
            "link_url": f"/fastlap/{challenge.get('slug') or challenge.get('id')}",
            "link_label": "Zur Challenge",
            **_auto_banner_ref("fastlap", challenge, *period),
        })
    return items


@settings_router.get("/public")
async def public_settings(response: Response):
    """Public-safe settings for branding on public pages."""
    response.headers["Cache-Control"] = "no-store"
    db = get_db()
    b = await db.settings.find_one({"id": "branding"}) or {}
    b.pop("_id", None)
    domain = (b.get("domain") or "https://lionsquad.at").strip()
    if domain and not domain.startswith(("http://", "https://")):
        domain = "https://" + domain
    tagline = b.get("tagline", "eSports Verein")
    if str(tagline).strip().lower() == "esports arena":
        tagline = "eSports Verein"
    # Vereinsdaten aus Dolibarr (#326) liegen über den Handfeldern, wenn der Schalter gesetzt ist;
    # die Datenschutzerklärung baut sich aus den Schaltern, die wirklich an sind (privacy_facts).
    from services import site_texts
    from services.platform_links import disabled_platforms
    legal_settings, facts = await site_texts.legal_context(db)
    legal_settings.pop("contact_ready", None)
    legal_settings.pop("missing_legal_fields", None)
    legal_settings["privacy_facts"] = facts
    return {
        "club_name": b.get("club_name", CLUB_NAME),
        "tagline": tagline,
        "site_title": b.get("site_title") or "THE LION SQUAD - eSPORTS",
        "site_description": b.get("site_description") or "Gaming und eSports Verein aus Tirol mit Community, Turnieren, Fast-Lap-Challenges, Events, Mitgliedschaft und Vereinsleben.",
        "primary_color": brand_or_default(b.get("primary_color")),
        "logo_url": b.get("logo_url"),
        "logo_light_url": b.get("logo_light_url"),
        "logo_dark_url": b.get("logo_dark_url"),
        "share_banner_url": b.get("share_banner_url"),
        "mascot_url": b.get("mascot_url"),
        "qr_logo_url": b.get("qr_logo_url"),
        "favicon_url": b.get("favicon_url"),
        "favicon_light_url": b.get("favicon_light_url"),
        "favicon_dark_url": b.get("favicon_dark_url"),
        "logo_wide_url": b.get("logo_wide_url"),
        "logo_tall_url": b.get("logo_tall_url"),
        # PNG-Größen des Standard-Favicons (#2073): 16/32/180/192/512, 180 ist das apple-touch-icon.
        "brand_icons": b.get("brand_icons") or {},
        "domain": domain,
        "timezone": b.get("timezone") or "Europe/Vienna",
        **legal_settings,
        "discord_invite_url": b.get("discord_invite_url") or "https://discord.com/invite/thelionsquadesports",
        "play_store_url": (b.get("play_store_url") or "").strip(),
        "app_store_url": (b.get("app_store_url") or "").strip(),
        "countdown_days": public_countdown_days(b.get("countdown_days")),
        "twitch_channel": b.get("twitch_channel") or "the_lion_squad_esports",
        "whatsapp_channel_url": b.get("whatsapp_channel_url") or "https://whatsapp.com/channel/0029VaaWufTGU3BNG6VOxo1I",
        "analytics_provider": b.get("analytics_provider") or "",
        "google_analytics_id": b.get("google_analytics_id") or "",
        "plausible_domain": b.get("plausible_domain") or "",
        "google_site_verification": b.get("google_site_verification") or "",
        "msvalidate_01": b.get("msvalidate_01") or "",
        "indexnow_key": b.get("indexnow_key") or "",
        "facebook_url": b.get("facebook_url") or "https://www.facebook.com/thelionsquadesports",
        "instagram_url": b.get("instagram_url") or "https://instagram.com/thelionsquadesports",
        "tiktok_url": b.get("tiktok_url") or "https://www.tiktok.com/@thelionsquadesports",
        "youtube_url": b.get("youtube_url") or "https://www.youtube.com/@TheLionSquadeSports",
        "social_links": await _public_social_links(db, b),
        "channels_from_dolibarr": bool(b.get("channels_from_dolibarr")),
        "disabled_platforms": sorted(disabled_platforms(b)),
        **public_auth_settings(await load_auth_settings(db)),
    }


@settings_router.get("/public/legal/{page}")
async def public_legal_page(page: str, response: Response):
    """Datenschutz, Impressum, Nutzungsbedingungen als fertige Abschnitte (#545) - dieselbe Quelle wie die
    Crawler-Vorschau, gebaut aus den öffentlichen Vereinsdaten und den Schaltern, die wirklich an sind."""
    response.headers["Cache-Control"] = "no-store"
    from services import site_texts
    legal, facts = await site_texts.legal_context(get_db())
    doc = site_texts.legal_page(page, legal, facts)
    if not doc:
        raise HTTPException(404, "Diese Rechtsseite gibt es nicht.")
    return doc


def _secret_state(value) -> str:
    """„missing“, „ok“ oder „unreadable“: ob ein gespeicherter Schlüssel sich mit dem aktuellen
    SETTINGS_ENCRYPTION_KEY lesen lässt (#546). Der Wert selbst verlässt diese Funktion nicht."""
    if not secret_is_configured(value):
        return "missing"
    try:
        decrypt_secret(value)
        return "ok"
    except RuntimeError:
        return "unreadable"


GROUP_LOGIN_MAIL = "Anmeldung und E-Mail"
GROUP_PLATFORMS = "Plattformen zum Verknüpfen"
GROUP_DISCORD = "Discord"
GROUP_OTHER = "Weitere Dienste"
UNREADABLE_TEXT = "gespeichert, aber nicht lesbar – SETTINGS_ENCRYPTION_KEY in der .env prüfen"


@settings_router.get("/integrations/overview")
async def integrations_overview(me: dict = Depends(require_area("system"))):
    """Alle Verbindungen auf einer Seite (#546): aktiv, aus, fehlt, Fehler - und „gespeichert, aber nicht
    lesbar“, wenn ein Schlüssel nicht zum aktuellen SETTINGS_ENCRYPTION_KEY passt (nach einem Server-Update
    die häufigste Ursache für „alle Verbindungen sind weg“). Nie Schlüssel oder Adressen in der Antwort."""
    from collections import Counter
    from services.platform_links import PLATFORMS, disabled_platforms, platform_catalog
    from services.media_scan import SETTINGS_ID as MEDIA_SCAN_ID, load_settings as load_media_scan
    from services.dolibarr_client import load_settings as load_dolibarr
    db = get_db()
    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0}) or {}
    email = await db.settings.find_one({"id": "email"}, {"_id": 0}) or {}
    mail = await db.settings.find_one({"id": "mail"}, {"_id": 0}) or {}
    discord = await db.settings.find_one({"id": "discord"}, {"_id": 0}) or {}
    media_raw = await db.settings.find_one({"id": MEDIA_SCAN_ID}, {"_id": 0}) or {}
    sync_state = await db.settings.find_one({"id": "dolibarr_sync_state"}, {"_id": 0}) or {}
    auth = await load_auth_settings(db)
    media = await load_media_scan(db)
    dolibarr = await load_dolibarr(db)
    rows: list[dict] = []

    def add(key: str, label: str, group: str, to: str, state: str, detail: str = ""):
        rows.append({"key": key, "label": label, "group": group, "to": to, "state": state, "detail": detail})

    # Anmeldung und E-Mail
    google_on = any(auth.get(k) for k in ("google_login_enabled", "google_registration_enabled", "google_linking_enabled"))
    if not auth.get("google_configured"):
        add("google", "Google", GROUP_LOGIN_MAIL, "/admin/settings/google", "missing", "keine Web-Client-ID")
    else:
        add("google", "Google", GROUP_LOGIN_MAIL, "/admin/settings/google", "active" if google_on else "off",
            "Client-ID gespeichert · Anmeldung mit Google an" if google_on else "Client-ID gespeichert · alle Google-Schalter aus")
    provider = str(mail.get("provider") or ("smtp" if mail.get("smtp_host") else "resend")).strip().lower()
    enabled = bool(mail.get("enabled", True)) if "enabled" in mail else bool(email.get("enabled", True))
    key_state = _secret_state(email.get("resend_api_key"))
    if key_state == "unreadable":
        add("resend", "Resend", GROUP_LOGIN_MAIL, "/admin/settings/resend", "unreadable", f"API-Key {UNREADABLE_TEXT}")
    elif key_state == "missing":
        add("resend", "Resend", GROUP_LOGIN_MAIL, "/admin/settings/resend", "missing", "kein API-Key")
    elif provider == "resend" and enabled:
        add("resend", "Resend", GROUP_LOGIN_MAIL, "/admin/settings/resend", "active", "Versandweg der Website")
    else:
        add("resend", "Resend", GROUP_LOGIN_MAIL, "/admin/settings/resend", "off", "API-Key gespeichert · Versand läuft über SMTP" if provider == "smtp" else "API-Key gespeichert · Versand ausgeschaltet")
    pass_state = _secret_state(mail.get("smtp_pass"))
    if pass_state == "unreadable":
        add("smtp", "SMTP", GROUP_LOGIN_MAIL, "/admin/settings/smtp", "unreadable", f"Passwort {UNREADABLE_TEXT}")
    elif not mail.get("smtp_host"):
        add("smtp", "SMTP", GROUP_LOGIN_MAIL, "/admin/settings/smtp", "missing", "kein Mailserver eingetragen")
    elif provider == "smtp" and enabled:
        add("smtp", "SMTP", GROUP_LOGIN_MAIL, "/admin/settings/smtp", "active", f"Versandweg der Website · {mail.get('smtp_host')}")
    else:
        add("smtp", "SMTP", GROUP_LOGIN_MAIL, "/admin/settings/smtp", "off", "Mailserver gespeichert · Versand läuft über Resend" if provider == "resend" else "Mailserver gespeichert · Versand ausgeschaltet")

    # Plattformen zum Verknüpfen
    off = disabled_platforms(branding)
    for key, spec in PLATFORMS.items():
        to = f"/admin/integrations/{key}"
        if key in off:
            add(key, spec["label"], GROUP_PLATFORMS, to, "off", "vom Verein abgeschaltet – erscheint nirgends (Haken unter Plattformen für Mitglieder)")
            continue
        if not spec.get("id_field") and key != "steam":
            add(key, spec["label"], GROUP_PLATFORMS, to, "active", "Mitglieder können verknüpfen · keine App nötig")
            continue
        if not spec.get("id_field"):
            api_state = _secret_state(branding.get("steam_api_key"))
            if api_state == "unreadable":
                add(key, spec["label"], GROUP_PLATFORMS, to, "unreadable", f"Steam-API-Schlüssel {UNREADABLE_TEXT}")
            else:
                add(key, spec["label"], GROUP_PLATFORMS, to, "active",
                    "Mitglieder können verknüpfen · mit Steam-API-Schlüssel auch der Anzeigename" if api_state == "ok" else "Mitglieder können verknüpfen · ohne Steam-API-Schlüssel nur die SteamID")
            continue
        client_id = str(branding.get(spec["id_field"]) or "").strip()
        if not spec.get("secret_field"):
            add(key, spec["label"], GROUP_PLATFORMS, to, "active" if client_id else "missing", "Mitglieder können verknüpfen" if client_id else "Application ID fehlt")
            continue
        secret_state = _secret_state(branding.get(spec["secret_field"]))
        if spec.get("extra_field"):
            extra_state = _secret_state(branding.get(spec["extra_field"]))
            if extra_state == "unreadable":
                add(key, spec["label"], GROUP_PLATFORMS, to, "unreadable", f"API Key {UNREADABLE_TEXT}")
                continue
            if extra_state == "missing" and client_id and secret_state == "ok":
                add(key, spec["label"], GROUP_PLATFORMS, to, "missing", "API Key fehlt")
                continue
        if secret_state == "unreadable":
            add(key, spec["label"], GROUP_PLATFORMS, to, "unreadable", f"Secret {UNREADABLE_TEXT}")
        elif not client_id and secret_state == "missing":
            add(key, spec["label"], GROUP_PLATFORMS, to, "missing", "Client-ID und Secret fehlen")
        elif not client_id:
            add(key, spec["label"], GROUP_PLATFORMS, to, "missing", "Client-ID fehlt")
        elif secret_state == "missing":
            add(key, spec["label"], GROUP_PLATFORMS, to, "missing", "Secret fehlt")
        else:
            add(key, spec["label"], GROUP_PLATFORMS, to, "active", "Mitglieder können verknüpfen")

    # Discord: Meldungen über den Bot (#566) - je Zweck ein Kanal; ohne Bot keine Meldung
    channels = discord.get("channels") if isinstance(discord.get("channels"), dict) else {}
    chosen = [name for name, value in channels.items() if str(value or "").strip()]
    if not chosen:
        add("discord_channels", "Discord-Meldungen", GROUP_DISCORD, "/admin/integrations/discord", "missing", "kein Kanal gewählt")
    elif not discord.get("bot_enabled"):
        add("discord_channels", "Discord-Meldungen", GROUP_DISCORD, "/admin/integrations/discord", "off", f"{len(chosen)} Kanal/Kanäle gewählt · Bot aus – ohne Bot keine Meldung")
    else:
        add("discord_channels", "Discord-Meldungen", GROUP_DISCORD, "/admin/integrations/discord", "active", f"{len(chosen)} Kanal/Kanäle, Versand über den Bot")
    bot_state = _secret_state(discord.get("bot_token"))
    if bot_state == "unreadable":
        add("discord_bot", "Discord-Bot", GROUP_DISCORD, "/admin/integrations/discord", "unreadable", f"Bot-Token {UNREADABLE_TEXT}")
    elif bot_state == "missing":
        add("discord_bot", "Discord-Bot", GROUP_DISCORD, "/admin/integrations/discord", "missing", "kein Bot-Token")
    elif discord.get("bot_enabled"):
        add("discord_bot", "Discord-Bot", GROUP_DISCORD, "/admin/integrations/discord", "active", "Bot läuft")
    else:
        add("discord_bot", "Discord-Bot", GROUP_DISCORD, "/admin/integrations/discord", "off", "Token gespeichert · Bot aus")

    # Weitere Dienste
    analytics = str(branding.get("analytics_provider") or "").strip().lower()
    add("analytics", "Analytics", GROUP_OTHER, "/admin/settings/seo", "active" if analytics else "off",
        {"google": "Google Analytics 4", "plausible": "Plausible"}.get(analytics, "kein Statistikdienst"))
    scan_provider = str(media.get("provider") or "off").strip().lower()
    if scan_provider == "google_vision":
        vision_state = _secret_state(media_raw.get("google_api_key"))
        if vision_state == "unreadable":
            add("media_scan", "Bildprüfung", GROUP_OTHER, "/admin/moderation", "unreadable", f"Google-Schlüssel {UNREADABLE_TEXT}")
        elif vision_state == "missing":
            add("media_scan", "Bildprüfung", GROUP_OTHER, "/admin/moderation", "missing", "Google Cloud Vision gewählt, aber kein Schlüssel")
        else:
            add("media_scan", "Bildprüfung", GROUP_OTHER, "/admin/moderation", "active", "Google Cloud Vision")
    elif scan_provider not in ("", "off"):
        add("media_scan", "Bildprüfung", GROUP_OTHER, "/admin/moderation", "active", f"eigener Server ({scan_provider})")
    else:
        add("media_scan", "Bildprüfung", GROUP_OTHER, "/admin/moderation", "off", "aus")
    doli_state = _secret_state(dolibarr.get("api_key"))
    last_error = sync_state.get("last_error") if isinstance(sync_state.get("last_error"), dict) else None
    if doli_state == "unreadable":
        add("dolibarr", "Dolibarr", GROUP_OTHER, "/admin/dolibarr?tab=connection", "unreadable", f"API-Schlüssel {UNREADABLE_TEXT}")
    elif doli_state == "missing":
        add("dolibarr", "Dolibarr", GROUP_OTHER, "/admin/dolibarr?tab=connection", "missing", "kein API-Schlüssel")
    elif str(dolibarr.get("mode") or "off") == "off":
        add("dolibarr", "Dolibarr", GROUP_OTHER, "/admin/dolibarr?tab=connection", "off", "Modus aus")
    elif last_error:
        add("dolibarr", "Dolibarr", GROUP_OTHER, "/admin/dolibarr?tab=connection", "error", f"letzter Abgleich: {last_error.get('kind') or 'Fehler'} {last_error.get('text') or ''}".strip())
    else:
        add("dolibarr", "Dolibarr", GROUP_OTHER, "/admin/dolibarr?tab=connection", "active", f"Modus {dolibarr.get('mode')}")
    add("play", "Google Play", GROUP_OTHER, "/admin/settings/branding", "active" if str(branding.get("play_store_url") or "").strip() else "missing",
        "Play-Store-Link gesetzt" if str(branding.get("play_store_url") or "").strip() else "kein Play-Store-Link")
    add("appstore", "App Store (iOS)", GROUP_OTHER, "/admin/settings/branding", "active" if str(branding.get("app_store_url") or "").strip() else "missing",
        "App-Store-Link gesetzt" if str(branding.get("app_store_url") or "").strip() else "kein App-Store-Link")

    counts = Counter(row["state"] for row in rows)
    return {
        "items": rows,
        "summary": {state: counts.get(state, 0) for state in ("active", "off", "missing", "unreadable", "error")},
        "groups": [GROUP_LOGIN_MAIL, GROUP_PLATFORMS, GROUP_DISCORD, GROUP_OTHER],
        # Haken je Plattform (#558): Socials und Spielkonten, verknüpfbar oder getippt.
        "platforms": platform_catalog(branding),
    }


@settings_router.get("/site-banner")
async def get_site_banner(response: Response, me: dict | None = Depends(get_optional_user)):
    response.headers["Cache-Control"] = "no-store"
    data = await list_site_banners(response, me)
    first = (data.get("items") or [None])[0]
    if not first:
        return {"enabled": False}
    return first


@settings_router.get("/site-banners")
async def list_site_banners(response: Response, me: dict | None = Depends(get_optional_user), channel: Optional[str] = Query(None)):
    """Aktive Banner; ``?channel=app`` nur die für die App freigegebenen (#245), sonst die der Website."""
    response.headers["Cache-Control"] = "no-store"
    db = get_db()
    manual = await db.site_banners.find({}, {"_id": 0}).sort([("priority", -1), ("updated_at", -1)]).to_list(100)
    # The legacy branding banner is intentionally no longer emitted. The
    # Banner-Manager owns public notice bars from here on.
    all_docs = manual + await _auto_site_banners(db)
    wanted = "app" if channel == "app" else "web"
    from services.visibility import sees_member_content
    member_view = await sees_member_content(me, look_up_membership=False)
    active = [doc for doc in all_docs if _banner_active(doc, me, member_view) and wanted in banner_channels(doc)]
    # Views und Klicks bleiben intern (#2352) - die öffentliche Antwort trägt sie nicht.
    items = [_public_banner_doc(doc) for doc in active]
    items.sort(key=lambda row: (int(row.get("priority") or 0), row.get("id") or ""), reverse=True)
    return {"items": items[:8]}


@settings_router.get("/site-banners/admin")
async def admin_site_banners(me: dict = Depends(require_area("content"))):
    db = get_db()
    rows = await db.site_banners.find({}, {"_id": 0}).sort([("priority", -1), ("updated_at", -1)]).to_list(200)
    stats_rows = await db.site_banner_stats.find({"id": {"$in": [row["id"] for row in rows if row.get("id")]}}, {"_id": 0}).to_list(200)
    stats = {row["id"]: row for row in stats_rows}
    return [_admin_banner_doc(row, stats.get(row.get("id"))) | {
        "starts_at": row.get("starts_at") or "",
        "ends_at": row.get("ends_at") or "",
    } for row in rows]


@settings_router.get("/site-banners/admin/auto")
async def admin_auto_site_banners(me: dict = Depends(require_area("content"))):
    """Gerade laufende automatische Banner mit Zahlen (#2352) - nur lesbar; geschaltet wird am Turnier, an der
    Challenge bzw. am Server (``manage_url``)."""
    db = get_db()
    rows = await _auto_site_banners(db)
    stats_rows = await db.site_banner_stats.find({"id": {"$in": [row["id"] for row in rows]}}, {"_id": 0}).to_list(200)
    stats = {row["id"]: row for row in stats_rows}
    items = []
    for row in sorted(rows, key=lambda r: (-int(r.get("priority") or 0), r["id"])):
        kind = row.get("ref_kind") or ""
        items.append({
            "id": row["id"],
            "kind": kind,
            "template": row.get("template") or "",
            "title": row.get("ref_title") or "",
            "text": row.get("text") or "",
            "period_start": row.get("period_start") or "",
            "period_end": row.get("period_end") or "",
            "manage_url": AUTO_BANNER_MANAGE_URLS.get(kind, "").format(id=row.get("ref_id") or ""),
            "stats": _banner_stats_view(stats.get(row["id"])),
        })
    return {"items": items}


@settings_router.get("/site-banners/admin/stats/tournament/{tid}")
async def admin_tournament_banner_stats(tid: str, me: dict = Depends(require_lead_of("manage"))):
    """Zahlen der automatischen Banner eines Turniers (#2352), je Vorlage - auch nach dem Ende des Banners."""
    db = get_db()
    row = await db.tournaments.find_one({"$or": [{"id": tid}, {"slug": tid}]}, {"_id": 0, "id": 1})
    if not row:
        raise HTTPException(404, "Turnier nicht gefunden")
    return await _auto_banner_stats_for(db, "auto-tournament", row["id"])


@settings_router.get("/site-banners/admin/stats/fastlap/{cid}")
async def admin_fastlap_banner_stats(cid: str, me: dict = Depends(require_admin())):
    """Zahlen der automatischen Banner einer Fast-Lap-Challenge (#2352) - Rechte wie beim Bearbeiten der Challenge."""
    db = get_db()
    row = await db.f1_challenges.find_one({"$or": [{"id": cid}, {"slug": cid}]}, {"_id": 0, "id": 1})
    if not row:
        raise HTTPException(404, "Challenge nicht gefunden")
    return await _auto_banner_stats_for(db, "auto-fastlap", row["id"])


@settings_router.post("/site-banners/admin")
async def create_site_banner(body: SiteBannerPayload, me: dict = Depends(require_area("content"))):
    db = get_db()
    now = now_utc().isoformat()
    doc = {
        **body.model_dump(),
        "id": new_id(),
        "created_at": now,
        "updated_at": now,
        "created_by": me["id"],
        "source": "manual",
    }
    await db.site_banners.insert_one(doc)
    doc.pop("_id", None)
    return doc


@settings_router.patch("/site-banners/admin/{banner_id}")
@settings_router.put("/site-banners/admin/{banner_id}")
async def update_site_banner(banner_id: str, body: SiteBannerPatch, me: dict = Depends(require_area("content"))):
    db = get_db()
    updates = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    if not updates:
        raise HTTPException(400, "Keine Änderungen.")
    updates["updated_at"] = now_utc().isoformat()
    res = await db.site_banners.update_one({"id": banner_id}, {"$set": updates})
    if res.matched_count == 0:
        raise HTTPException(404, "Banner nicht gefunden.")
    return await db.site_banners.find_one({"id": banner_id}, {"_id": 0})


@settings_router.delete("/site-banners/admin/{banner_id}")
async def delete_site_banner(banner_id: str, me: dict = Depends(require_area("content"))):
    db = get_db()
    res = await db.site_banners.delete_one({"id": banner_id})
    if res.deleted_count == 0:
        raise HTTPException(404, "Banner nicht gefunden.")
    return {"ok": True}


# Zähler der Banner (#931): beide Wege gehen ohne Anmeldung, deshalb je Adresse gebremst - und gezählt wird nur ein
# Banner, den es gibt. Die Website meldet jeden Banner einmal je Besuch; im Vereins-WLAN teilen sich viele eine Adresse,
# darum liegt die Grenze der Einblendungen höher als die der Klicks.
BANNER_IMPRESSION_LIMIT = 60  # je Adresse und Minute
BANNER_CLICK_LIMIT = 30


async def _known_banner(db, banner_id: str) -> bool:
    if await db.site_banners.find_one({"id": banner_id}, {"_id": 0, "id": 1}):
        return True
    return banner_id.startswith("auto-") and any(doc.get("id") == banner_id for doc in await _auto_site_banners(db))


async def _count_banner(request: Request, banner_id: str, counter: str, stamp: str, limit: int) -> dict:
    await enforce_rate_limit(request, f"site-banner:{counter}", limit=limit, window_seconds=60)
    db = get_db()
    # Eine unbekannte Kennung bekommt dieselbe Antwort, legt aber keine Zeile an: sonst ließe sich die Sammlung mit
    # erfundenen Kennungen füllen. Ein gerade gelöschter Banner in einem offenen Browser ist so auch kein Fehler.
    if await _known_banner(db, banner_id):
        await db.site_banner_stats.update_one(
            {"id": banner_id},
            {"$inc": {counter: 1}, "$set": {stamp: now_utc().isoformat()}, "$setOnInsert": {"id": banner_id}},
            upsert=True,
        )
    return {"ok": True}


@settings_router.post("/site-banners/impression")
async def track_site_banner_impression(body: SiteBannerStatBody, request: Request):
    return await _count_banner(request, body.banner_id, "impressions", "last_impression_at", BANNER_IMPRESSION_LIMIT)


@settings_router.post("/site-banners/click")
async def track_site_banner_click(body: SiteBannerStatBody, request: Request):
    return await _count_banner(request, body.banner_id, "clicks", "last_click_at", BANNER_CLICK_LIMIT)


# Absender, Antworten-an und „Versand aktiv“ gelten für Resend und SMTP gleich (#2119 ML3). Sie stehen in `settings.mail`
# - dort liest der Versand zuerst (services/mail_queue.get_mail_settings). Ältere Installationen haben sie nur in
# `settings.email`; die gelten, bis jemand sie neu speichert. Beide Abschnitte zeigen den Wert, der wirklich gilt.
SHARED_SENDER_FIELDS = ("sender_name", "sender_email", "reply_to_email", "enabled")


async def _shared_sender(db) -> dict:
    mail = await db.settings.find_one({"id": "mail"}, {"_id": 0}) or {}
    legacy = await db.settings.find_one({"id": "email"}, {"_id": 0}) or {}
    sender_email = mail.get("sender_email") or legacy.get("sender_email") or ""
    return {
        "sender_name": mail.get("sender_name") or legacy.get("sender_name") or "",
        "sender_email": sender_email,
        "reply_to_email": mail.get("reply_to_email") or legacy.get("reply_to_email") or sender_email,
        "enabled": bool(mail["enabled"]) if "enabled" in mail else bool(legacy.get("enabled", True)),
    }


async def _save_shared_sender(db, updates: dict, actor_id: str) -> list[str]:
    """Die gemeinsamen Absender-Felder nach `settings.mail` - gleich, aus welchem Abschnitt sie kommen."""
    shared = {key: updates.pop(key) for key in SHARED_SENDER_FIELDS if key in updates}
    if not shared:
        return []
    current = await db.settings.find_one({"id": "mail"}, {"_id": 0}) or {}
    changed = _changed_setting_fields(current, shared)
    if changed:
        await db.settings.update_one({"id": "mail"}, {"$set": {**shared, "updated_at": now_utc().isoformat()}, "$setOnInsert": {"id": "mail"}}, upsert=True)
        await _audit_settings_change(db, "settings.smtp.update", "mail", actor_id, changed)
    return changed


@settings_router.get("/email")
async def get_email_settings(me: dict = Depends(require_club_admin())):
    db = get_db()
    s = await db.settings.find_one({"id": "email"}, {"_id": 0}) or {}
    # Mask the API key
    if s.get("resend_api_key"):
        s["resend_api_key_masked"] = "********"
        s.pop("resend_api_key", None)
    s.update(await _shared_sender(db))
    return s


@settings_router.put("/email")
async def update_email_settings(body: EmailSettings, me: dict = Depends(require_club_admin())):
    db = get_db()
    updates = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    shared_changed = await _save_shared_sender(db, updates, me["id"])
    clear_secret = bool(updates.pop("clear_resend_api_key", False))
    unset = {"resend_api_key": ""} if clear_secret else {}
    # Only overwrite api_key if a non-empty value given
    if "resend_api_key" in updates and not updates["resend_api_key"]:
        updates.pop("resend_api_key")
    elif "resend_api_key" in updates:
        updates["resend_api_key"] = encrypt_secret(updates["resend_api_key"])
    current = await db.settings.find_one({"id": "email"}, {"_id": 0}) or {}
    changed_fields = _changed_setting_fields(current, updates, unset)
    if not changed_fields:
        return {"ok": True, "changed": bool(shared_changed)}
    updates["updated_at"] = now_utc().isoformat()
    operation = {"$set": updates, "$setOnInsert": {"id": "email"}}
    if unset:
        operation["$unset"] = unset
    await db.settings.update_one({"id": "email"}, operation, upsert=True)
    await _audit_settings_change(db, "settings.email.update", "email", me["id"], changed_fields)
    return {"ok": True, "changed": True}


class NotificationDigestSettings(BaseModel):
    """Vorgaben der Sammel-Mail (#1662): Rhythmus für alle ohne eigene Wahl, Uhrzeit täglich, Wochentag und Uhrzeit
    wöchentlich - Wiener Zeit. Ein Teil-PUT ändert nur, was er schickt."""
    model_config = ConfigDict(extra="forbid")

    default_rhythm: Optional[Literal["instant", "daily", "weekly"]] = None
    daily_time: Optional[str] = Field(default=None, max_length=5)
    weekly_weekday: Optional[int] = Field(default=None, ge=0, le=6)
    weekly_time: Optional[str] = Field(default=None, max_length=5)


@settings_router.get("/notification-digest")
async def get_notification_digest_settings(me: dict = Depends(require_club_admin())):
    from services import mail_digest

    db = get_db()
    cfg = await mail_digest.load_settings(db)
    return {"settings": cfg, "defaults": dict(mail_digest.DEFAULTS),
            "schedules": {rhythm: mail_digest.schedule_text(rhythm, cfg) for rhythm in mail_digest.RHYTHMS}}


@settings_router.put("/notification-digest")
async def update_notification_digest_settings(body: NotificationDigestSettings, me: dict = Depends(require_club_admin())):
    from services import mail_digest
    from services.quiet_hours_rules import parse_time

    db = get_db()
    updates = body.model_dump(exclude_unset=True, exclude_none=True)
    for field in ("daily_time", "weekly_time"):
        if field in updates and parse_time(updates[field]) is None:
            raise HTTPException(status_code=422, detail="Bitte eine Uhrzeit wie 07:00 angeben.")
    current = await db.settings.find_one({"id": mail_digest.SETTINGS_ID}, {"_id": 0}) or {}
    changed = _changed_setting_fields(current, updates, {})
    if changed:
        await db.settings.update_one({"id": mail_digest.SETTINGS_ID},
                                     {"$set": {**updates, "updated_at": now_utc().isoformat()}, "$setOnInsert": {"id": mail_digest.SETTINGS_ID}},
                                     upsert=True)
        await _audit_settings_change(db, "settings.notification_digest.update", mail_digest.SETTINGS_ID, me["id"], changed)
    return await get_notification_digest_settings(me)


@settings_router.get("/notification-digest/preview")
async def preview_notification_digest(me: dict = Depends(require_club_admin())):
    """Die Sammel-Mail mit Beispielzeilen und dem Namen der ansehenden Person - es wird nichts verschickt."""
    from services import mail_digest

    return await mail_digest.preview(get_db(), me.get("display_name") or me.get("username") or "")


async def _link_token(request: Request, token: str) -> str:
    """Der Schlüssel eines Links ohne Login: aus der Query (Mail-Programme posten mit RFC 8058 ein Formular an die Adresse
    aus der Kopfzeile) oder aus einem JSON-Body ``{"token": …}`` - so schickt ihn die Seite, nachdem sie ihn aus der Adresse
    genommen hat (#1662). Ein Formular-Body wird nie als JSON gelesen."""
    if token:
        return token
    if "application/json" not in (request.headers.get("content-type") or "").lower():
        return ""
    try:
        data = await request.json()
    except Exception:  # noqa: BLE001 - kaputter Body heißt: kein Schlüssel
        return ""
    value = data.get("token") if isinstance(data, dict) else None
    return value[:200] if isinstance(value, str) else ""


@settings_router.post("/notification-digest/instant")
async def notification_digest_instant(request: Request, token: str = Query("", max_length=200)):
    """Zurück auf Einzelmails mit einem Klick aus der Sammel-Mail (#1662) - ohne Login, nur mit dem signierten Schlüssel;
    ändert nur den Rhythmus. Der Schlüssel kommt im Body (die Seite) oder als Query. Gezählt werden wie bei der
    Newsletter-Abmeldung nur ungültige Versuche je Adresse."""
    from services.mail_digest_link import switch_to_instant
    from services.rate_limit import enforce_rate_limit

    result = await switch_to_instant(get_db(), await _link_token(request, token))
    if result is None:
        await enforce_rate_limit(request, "mail_digest:instant:ip", limit=30, window_seconds=3600,
                                 message="Zu viele ungültige Links. Bitte warte noch {wait}.")
        raise HTTPException(400, "Der Link ist ungültig. Den Rhythmus stellst du auch im Profil unter Benachrichtigungen → E-Mail um.")
    return result


@settings_router.post("/email/test")
async def send_test(body: TestEmailBody, me: dict = Depends(require_club_admin())):
    res = await send_template("test", body.to, branding=CLUB_NAME, queue=False)
    return res


# Verteilen (#1359): den Newsletter einer News schickt die Redaktion, den eines Events, wer das Event bearbeiten darf
# (Turnierleitung) - Entscheidung des Betreibers vom 07.10.2026. Ein zweites Mal senden nur Redaktion und System. Der
# Kasten im Editor bekommt nur die Zahl der Empfänger, nie Namen oder Adressen.
NEWSLETTER_SEND_AREAS = {"news": {"content", "system"}, "event": {"tournaments", "content", "system"}}
NEWSLETTER_RESEND_AREAS = {"content", "system"}
NEWSLETTER_ANNOUNCEMENTS = {
    "members": "Mitglieder bekommen eine Meldung in der App und in der Glocke – „Nur Mitglieder“.",
    "internal": "Die Vereinsverwaltung bekommt eine Meldung in der App und in der Glocke – „Nur intern“. Ein Newsletter geht dafür nicht hinaus.",
}
NEWSLETTER_NO_ANNOUNCEMENT = "Keine eigene Meldung – öffentliche Beiträge gehen über Newsletter und Discord."


async def _newsletter_rights(me: dict, kind: str) -> tuple[bool, bool]:
    """(senden, ein zweites Mal senden) - nach Bereich, mit Zwei-Faktor wie jeder Adminbereich."""
    from services.permissions import areas_for, needs_mfa

    if needs_mfa(me):
        return False, False
    areas = await areas_for(me)
    return bool(areas & NEWSLETTER_SEND_AREAS[kind]), bool(areas & NEWSLETTER_RESEND_AREAS)


async def _require_newsletter_send(me: dict, kind: str) -> tuple[bool, bool]:
    from services.permissions import MFA_MESSAGE, missing_area_message, needs_mfa

    rights = await _newsletter_rights(me, kind)
    if not rights[0]:
        if needs_mfa(me):
            raise HTTPException(403, MFA_MESSAGE)
        raise HTTPException(403, missing_area_message(["content"] if kind == "news" else ["tournaments", "content"]))
    return rights


async def _newsletter_box(item: dict, kind: str, rights: tuple[bool, bool]) -> dict:
    """Was der Kasten „Verteilen“ zeigt: Stand, Zahl der Empfänger, wer senden darf, welche Meldung rausgeht."""
    from services.notification_preferences import newsletter_recipients

    visibility = item.get("visibility") or "public"
    published = item.get("published", True) is not False if kind == "news" else item.get("status") not in {"draft", "archived", "cancelled"}
    internal = visibility == "internal"
    recipients = 0 if internal else len(await newsletter_recipients(visibility))
    sent_at = item.get("newsletter_sent_at")
    state = "sent" if sent_at else "internal" if internal else "draft" if not published else "ready"
    return {
        "kind": kind, "source_id": item.get("id"), "title": item.get("title") or item.get("name"), "visibility": visibility,
        "state": state, "recipients": recipients, "sent_at": sent_at, "sent_count": int(item.get("newsletter_sent_count") or 0),
        "can_send": rights[0], "can_resend": rights[1],
        "announcement": NEWSLETTER_ANNOUNCEMENTS.get(visibility, NEWSLETTER_NO_ANNOUNCEMENT),
        "announced_at": item.get("members_notified_at"), "announced_count": int(item.get("members_notified_count") or 0),
        # Ältere Aufrufer lesen diese Namen.
        "already_sent_at": sent_at, "already_sent_count": int(item.get("newsletter_sent_count") or 0),
    }


@settings_router.get("/newsletter/state")
async def newsletter_state(kind: Literal["news", "event"], id: str = Query(..., max_length=120), me: dict = Depends(get_current_user)):
    rights = await _require_newsletter_send(me, kind)
    item = await _newsletter_source(kind, id)
    return await _newsletter_box(item, kind, rights)


NEWSLETTER_AUDIENCES = {"public", "community", "members", "internal"}


@settings_router.get("/newsletter/audience")
async def newsletter_audience(kind: Literal["news", "event"], visibility: str = Query("public", max_length=20),
                              me: dict = Depends(get_current_user)):
    """Wie viele den Newsletter bei dieser Sichtbarkeit bekämen (#2122 NW1) - für die Rückfrage vor dem Veröffentlichen,
    auch bevor der Beitrag gespeichert ist. Nur die Zahl, nie Namen oder Adressen."""
    from services.notification_preferences import newsletter_recipients

    await _require_newsletter_send(me, kind)
    audience = visibility if visibility in NEWSLETTER_AUDIENCES else "public"
    internal = audience == "internal"
    return {
        "kind": kind, "visibility": audience, "internal": internal,
        "recipients": 0 if internal else len(await newsletter_recipients(audience)),
        "announcement": NEWSLETTER_ANNOUNCEMENTS.get(audience, NEWSLETTER_NO_ANNOUNCEMENT),
    }


@settings_router.post("/newsletter/preview")
async def newsletter_preview(body: NewsletterTriggerBody, me: dict = Depends(get_current_user)):
    """Stand des Kastens und die Mail, wie sie hinausginge (#2119 ML5) - Anrede mit dem eigenen Namen, nichts wird
    eingereiht."""
    from services.notification_preferences import preview_newsletter

    rights = await _require_newsletter_send(me, body.kind)
    item = await _newsletter_source(body.kind, body.id)
    box = await _newsletter_box(item, body.kind, rights)
    box["mail"] = await preview_newsletter(body.kind, item, me.get("display_name") or me.get("username") or "")
    return box


@settings_router.post("/newsletter/unsubscribe")
async def newsletter_unsubscribe(request: Request, token: str = Query("", max_length=200)):
    """Newsletter mit einem Klick abbestellen (#2119 ML4) - ohne Login, nur mit dem Schlüssel aus der Mail. Mail-Programme
    schicken dabei „List-Unsubscribe=One-Click“ als Formular (RFC 8058); der Inhalt spielt keine Rolle.

    Gezählt werden nur ungültige Versuche je Adresse: gültige Klicks kommen bei großen Mail-Anbietern gesammelt von
    wenigen Servern und dürfen nie an einer Grenze scheitern."""
    from services.newsletter_unsubscribe import unsubscribe
    from services.rate_limit import enforce_rate_limit

    result = await unsubscribe(get_db(), await _link_token(request, token))
    if result is None:
        await enforce_rate_limit(request, "newsletter:unsubscribe:ip", limit=30, window_seconds=3600,
                                 message="Zu viele ungültige Abmeldelinks. Bitte warte noch {wait}.")
        raise HTTPException(400, "Der Abmeldelink ist ungültig. Den Newsletter kannst du auch im Profil unter Benachrichtigungen abbestellen.")
    return result


@settings_router.get("/newsletter/history")
async def newsletter_history(me: dict = Depends(require_club_admin())):
    """Verlauf für System (#1359): welche News und Events wann an wie viele gingen - ohne Rohwerte, ohne Empfänger."""
    db = get_db()
    items = []
    fields = {"_id": 0, "id": 1, "title": 1, "name": 1, "slug": 1, "visibility": 1, "newsletter_sent_at": 1, "newsletter_sent_count": 1, "newsletter_sent_by": 1}
    async for post in db.news_posts.find({"newsletter_sent_at": {"$nin": [None, ""]}}, fields).sort("newsletter_sent_at", -1).limit(100):
        items.append({"kind": "news", **post})
    async for event in db.events.find({"newsletter_sent_at": {"$nin": [None, ""]}}, fields).sort("newsletter_sent_at", -1).limit(100):
        items.append({"kind": "event", **event})
    actor_ids = sorted({row.get("newsletter_sent_by") for row in items if row.get("newsletter_sent_by")})
    names = {}
    if actor_ids:
        async for user in db.users.find({"id": {"$in": actor_ids}}, {"_id": 0, "id": 1, "display_name": 1, "username": 1}):
            names[user["id"]] = user.get("display_name") or user.get("username")
    items.sort(key=lambda row: str(row.get("newsletter_sent_at") or ""), reverse=True)
    return {"items": [{
        "kind": row["kind"], "id": row.get("id"), "slug": row.get("slug"), "title": row.get("title") or row.get("name"),
        "visibility": row.get("visibility") or "public", "sent_at": row.get("newsletter_sent_at"),
        "sent_count": int(row.get("newsletter_sent_count") or 0),
        "sent_by": names.get(row.get("newsletter_sent_by")) if row.get("newsletter_sent_by") else None,
    } for row in items[:100]]}


@settings_router.post("/newsletter/send")
async def newsletter_send(body: NewsletterTriggerBody, me: dict = Depends(get_current_user)):
    rights = await _require_newsletter_send(me, body.kind)
    db = get_db()
    from services.notification_preferences import enqueue_newsletter_for_item
    item = await _newsletter_source(body.kind, body.id)
    if item.get("newsletter_sent_at") and body.force and not rights[1]:
        raise HTTPException(403, "Ein zweites Mal senden nur Redaktion und System – der Newsletter ist schon hinausgegangen.")
    if item.get("newsletter_sent_at") and not body.force:
        return {
            "ok": True,
            "skipped": True,
            "reason": "already_sent",
            "queued": 0,
            "sent_at": item.get("newsletter_sent_at"),
            "sent_count": item.get("newsletter_sent_count") or 0,
        }
    suffix = f":manual:{now_utc().isoformat()}" if body.force else ""
    result = await enqueue_newsletter_for_item(body.kind, item, dedupe_suffix=suffix)
    # Entwurf oder „Nur intern“ (#1359): nichts ging hinaus - also auch nicht als gesendet merken.
    blocked = {
        "not_published": "Der Beitrag ist noch nicht veröffentlicht – der Newsletter geht beim Veröffentlichen von selbst hinaus.",
        "not_announced": "Das Event ist noch ein Entwurf – der Newsletter geht beim Ankündigen von selbst hinaus.",
        "internal_visibility": "„Nur intern“ geht nicht als Newsletter hinaus – die Vereinsverwaltung bekommt eine Meldung.",
        "app_only": "„Nur App“ geht nicht als Newsletter hinaus – die Mail führt zur Website, die den Beitrag nicht zeigt.",
    }
    if result.get("reason") in blocked:
        raise HTTPException(409, blocked[result["reason"]])
    queued = int(result.get("queued") or 0)
    collection = db.news_posts if body.kind == "news" else db.events
    await collection.update_one(
        {"id": item.get("id")},
        {"$set": {
            "newsletter_sent_at": now_utc().isoformat(),
            "newsletter_sent_count": queued,
            "newsletter_sent_by": me["id"],
        }},
    )
    await db.audit_logs.insert_one({
        "id": new_id(),
        "action": "newsletter.manual_send",
        "actor_id": me["id"],
        "target_id": item.get("id"),
        "data": {"kind": body.kind, "queued": queued, "force": body.force},
        "created_at": now_utc().isoformat(),
    })
    return {"ok": True, **result}


# ---------- Phase 8: SMTP & Mail Queue ----------
class SmtpSettings(BaseModel):
    provider: Optional[Literal["smtp", "resend"]] = None
    smtp_host: Optional[str] = None
    smtp_port: Optional[int] = None
    smtp_user: Optional[str] = None
    smtp_pass: Optional[str] = None
    clear_smtp_pass: Optional[bool] = None
    smtp_auth: Optional[Literal["auto", "login", "none"]] = None
    smtp_security: Optional[Literal["auto", "starttls", "tls", "none"]] = None
    smtp_tls_verify: Optional[bool] = None
    smtp_envelope_from: Optional[str] = None
    smtp_helo_name: Optional[str] = None
    sender_name: Optional[str] = None
    sender_email: Optional[str] = None
    reply_to_email: Optional[str] = None
    message_id_domain: Optional[str] = None
    enabled: Optional[bool] = None


@settings_router.get("/smtp")
async def get_smtp_settings(me: dict = Depends(require_club_admin())):
    db = get_db()
    s = await db.settings.find_one({"id": "mail"}, {"_id": 0}) or {}
    if s.get("smtp_pass"):
        s["smtp_pass_masked"] = "••••••••"
    s.pop("smtp_pass", None)
    s.setdefault("provider", "smtp" if s.get("smtp_host") else "resend")
    s.setdefault("smtp_auth", "login")
    if s.get("smtp_auth") == "auto":
        s["smtp_auth"] = "login"
    s.setdefault("smtp_security", "auto")
    s.setdefault("smtp_port", 587)
    s.setdefault("smtp_tls_verify", False)
    s.setdefault("smtp_helo_name", "")
    s.setdefault("message_id_domain", "")
    # Absender und Schalter: der Wert, der gilt - auch wenn er noch aus dem Resend-Teil stammt (#2119 ML3).
    s.update(await _shared_sender(db))
    return s


@settings_router.put("/smtp")
async def update_smtp_settings(body: SmtpSettings, me: dict = Depends(require_club_admin())):
    db = get_db()
    updates = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    clear_secret = bool(updates.pop("clear_smtp_pass", False))
    unset = {"smtp_pass": ""} if clear_secret else {}
    # Only overwrite password if a non-empty value given
    if "smtp_pass" in updates and not updates["smtp_pass"]:
        updates.pop("smtp_pass")
    elif "smtp_pass" in updates:
        updates["smtp_pass"] = encrypt_secret(updates["smtp_pass"])
    current = await db.settings.find_one({"id": "mail"}, {"_id": 0}) or {}
    changed_fields = _changed_setting_fields(current, updates, unset)
    if not changed_fields:
        return {"ok": True, "changed": False}
    updates["updated_at"] = now_utc().isoformat()
    operation = {"$set": updates, "$setOnInsert": {"id": "mail"}}
    if unset:
        operation["$unset"] = unset
    await db.settings.update_one({"id": "mail"}, operation, upsert=True)
    await _audit_settings_change(db, "settings.smtp.update", "mail", me["id"], changed_fields)
    return {"ok": True, "changed": True}


@settings_router.post("/smtp/test")
async def smtp_send_test(body: TestEmailBody, me: dict = Depends(require_club_admin())):
    from email_service import smtp_test
    return await smtp_test(body.to)


@settings_router.post("/smtp/diagnose")
async def smtp_diagnose(body: TestEmailBody, me: dict = Depends(require_club_admin())):
    from services.mail_queue import smtp_diagnose as run_smtp_diagnose
    return await run_smtp_diagnose(body.to)


@settings_router.get("/smtp/deliverability")
async def smtp_deliverability(me: dict = Depends(require_club_admin())):
    from services.mail_queue import smtp_deliverability as run_smtp_deliverability
    return await run_smtp_deliverability()


# Stände der Mail-Warteschlange (#1361). „Nochmal versuchen“ gibt es nur bei fehlgeschlagenen Mails - alles andere ist
# unterwegs, schon draußen oder bewusst ausgelassen; ein zweiter Versand würde die Person die Mail zweimal bekommen lassen.
MAIL_JOB_STATES = ("pending", "sending", "sent", "failed", "skipped")
MAIL_RETRY_REFUSALS = {
    "sent": "Diese Mail ist schon gesendet – ein zweites Mal geht sie nicht hinaus.",
    "pending": "Diese Mail wartet schon auf den Versand.",
    "sending": "Diese Mail wird gerade gesendet.",
    "skipped": "Diese Mail wurde übersprungen, weil der Versand aus war. Nochmal versuchen geht nur bei fehlgeschlagenen Mails.",
}


async def _mail_queue_rows(status: Optional[str], limit: int, address: str = "") -> list[dict]:
    """Die Liste der Warteschlange (#1418): Empfänger nur gekürzt (``to_masked``), keine ganze Adresse - auch nicht im
    Betreff oder in der Meldung des Mailservers. Die Suche nach einer Adresse trifft die ganze Adresse, zeigt aber
    ebenfalls nur gekürzt."""
    from services.mail_catalog import CATALOG
    from services.mail_queue import masked_job
    from services.query_filters import safe_regex
    db = get_db()
    q: dict = {}
    if status in MAIL_JOB_STATES:
        q["status"] = status
    term = safe_regex(address, max_len=254)
    if term:
        q["to"] = {"$regex": term, "$options": "i"}
    safe_limit = max(1, min(int(limit or 100), 500))
    jobs = await db.mail_jobs.find(q, {"_id": 0, "html": 0}).sort("created_at", -1).limit(safe_limit).to_list(safe_limit)
    rows = []
    for job in jobs:
        row = masked_job(job)
        # Die Vorlage mit ihrem deutschen Namen aus dem Mail-Katalog - keine Kennungen in der Liste.
        name = (CATALOG.get(str(job.get("template_key") or "")) or {}).get("name")
        if name:
            row["template_label"] = name
        rows.append(row)
    return rows


@settings_router.get("/mail-queue")
async def list_mail_queue(status: Optional[str] = None, limit: int = 100,
                          me: dict = Depends(require_club_admin())):
    return await _mail_queue_rows(status, limit)


class MailQueueSearchBody(BaseModel):
    q: str = Field(default="", max_length=254)
    status: Optional[str] = None
    limit: int = Field(default=100, ge=1, le=500)


@settings_router.post("/mail-queue/search")
async def search_mail_queue(body: MailQueueSearchBody, me: dict = Depends(require_club_admin())):
    """Nach Adresse suchen (#1418) - als POST, damit die gesuchte Adresse nicht in Adresszeile und Zugriffsprotokoll
    landet. Die Treffer stehen gekürzt da wie in der Liste."""
    return await _mail_queue_rows(body.status, body.limit, body.q)


REVEAL_LIMIT = 30
REVEAL_WINDOW_SECONDS = 3600


@settings_router.post("/mail-queue/{job_id}/recipient")
async def reveal_mail_recipient(job_id: str, request: Request, me: dict = Depends(require_club_admin())):
    """„Adresse zeigen“ (#1418): die ganze Empfänger-Adresse einer Zeile, nur für den Bereich System. Jedes Aufdecken
    steht im Protokoll (wer, wann, welche Mail) - die Adresse selbst nicht. POST, weil das Aufdecken etwas schreibt."""
    # Nach Codex-Prüfung: gedrosselt je Person, vor dem ersten Datenbankzugriff - wer Adressen der Reihe nach aufdeckt,
    # bekommt nach 30 in einer Stunde 429.
    await enforce_rate_limit(request, "mail_recipient_reveal", REVEAL_LIMIT, REVEAL_WINDOW_SECONDS, subject=me.get("id"))
    db = get_db()
    job = await db.mail_jobs.find_one({"id": job_id}, {"_id": 0, "id": 1, "to": 1, "template_key": 1})
    if not job:
        raise HTTPException(404, "Diese Mail gibt es nicht mehr.")
    await db.audit_logs.insert_one({
        "id": new_id(),
        "action": "mail_queue.recipient_revealed",
        "actor_id": me.get("id"),
        "target_id": job_id,
        "data": {"template_key": job.get("template_key")},
        "created_at": now_utc().isoformat(),
    })
    return {"id": job_id, "to": job.get("to") or ""}


@settings_router.get("/mail-queue/stats")
async def mail_queue_statistics(me: dict = Depends(require_club_admin())):
    from services.mail_queue import mail_queue_stats
    return await mail_queue_stats()


@settings_router.post("/mail-queue/process")
async def process_queue_now(me: dict = Depends(require_club_admin())):
    from services.mail_queue import process_mail_queue
    return await process_mail_queue(batch=20)


@settings_router.post("/mail-queue/recover")
async def recover_mail_queue(me: dict = Depends(require_club_admin())):
    from services.mail_queue import recover_stale_sending_jobs
    return {"recovered": await recover_stale_sending_jobs()}


@settings_router.post("/mail-queue/retry-failed")
async def retry_failed_mail_jobs(me: dict = Depends(require_club_admin())):
    from services.mail_queue import retry_failed_jobs
    return {"queued": await retry_failed_jobs()}


@settings_router.delete("/mail-queue/cleanup")
async def cleanup_mail_queue(days: int = 30, me: dict = Depends(require_club_admin())):
    from services.mail_queue import cleanup_sent_jobs
    return {"deleted": await cleanup_sent_jobs(days=days)}


@settings_router.post("/mail-queue/{job_id}/retry")
async def retry_mail_job(job_id: str, me: dict = Depends(require_club_admin())):
    """Eine fehlgeschlagene Mail nochmal versuchen (#1361). Der Stand wird im selben Schritt geprüft und gesetzt, damit
    zwei schnelle Klicks oder ein gleichzeitiger Versand keine zweite Mail auslösen."""
    db = get_db()
    res = await db.mail_jobs.update_one(
        {"id": job_id, "status": "failed", "redacted": {"$ne": True}},
        {"$set": {
            "status": "pending",
            "attempts": 0,
            "next_attempt_at": now_utc().isoformat(),
            "last_error": None,
            "updated_at": now_utc().isoformat(),
        }},
    )
    if res.matched_count == 0:
        job = await db.mail_jobs.find_one({"id": job_id}, {"_id": 0, "status": 1, "redacted": 1})
        if not job:
            raise HTTPException(404, "Diese Mail gibt es nicht mehr.")
        if job.get("redacted"):
            from services.mail_queue import REDACTED_RETRY

            raise HTTPException(409, REDACTED_RETRY)
        raise HTTPException(409, MAIL_RETRY_REFUSALS.get(job.get("status"), "Nochmal versuchen geht nur bei fehlgeschlagenen Mails."))
    return {"ok": True}


@settings_router.delete("/mail-queue/{job_id}")
async def delete_mail_job(job_id: str, me: dict = Depends(require_club_admin())):
    db = get_db()
    res = await db.mail_jobs.delete_one({"id": job_id})
    if res.deleted_count == 0:
        raise HTTPException(404, "Diese Mail gibt es nicht mehr.")
    return {"ok": True}


@settings_router.get("/branding")
async def get_branding(response: Response, me: dict = Depends(require_club_admin())):
    """Returns the branding doc, merging in social-default URLs so the admin form
    pre-fills with sensible defaults instead of empty fields."""
    response.headers["Cache-Control"] = "no-store"
    db = get_db()
    saved = (await db.settings.find_one({"id": "branding"}, {"_id": 0})) or {}
    defaults = {
        "site_title": "THE LION SQUAD - eSPORTS",
        "discord_invite_url": "https://discord.com/invite/thelionsquadesports",
        "twitch_channel": "the_lion_squad_esports",
        "whatsapp_channel_url": "https://whatsapp.com/channel/0029VaaWufTGU3BNG6VOxo1I",
        "facebook_url": "https://www.facebook.com/thelionsquadesports",
        "instagram_url": "https://instagram.com/thelionsquadesports",
        "tiktok_url": "https://www.tiktok.com/@thelionsquadesports",
        "youtube_url": "https://www.youtube.com/@TheLionSquadeSports",
    }
    for k, v in defaults.items():
        if not saved.get(k):
            saved[k] = v
    # Der alte Standard (services/brand_colors.py) zeigt sich als Vereinsfarbe (#2729) - so speichert das Formular beim nächsten Sichern die neue.
    if saved.get("primary_color"):
        saved["primary_color"] = brand_or_default(saved["primary_color"])
    saved["social_links"] = _social_links_from_branding(saved)
    return _hide_branding_secrets(saved)


@settings_router.put("/branding")
async def update_branding(body: BrandingSettings, me: dict = Depends(require_club_admin())):
    db = get_db()
    nullable_fields = set(BrandingSettings.model_fields.keys())
    raw = body.model_dump(exclude_unset=True)
    if raw.get("disabled_platforms") is not None:
        from services.platform_links import MANUAL_PLATFORMS, PLATFORMS as LINK_PLATFORMS
        known = set(LINK_PLATFORMS) | set(MANUAL_PLATFORMS)
        unknown = sorted({str(key) for key in raw["disabled_platforms"] if str(key) not in known})
        if unknown:
            raise HTTPException(400, f"Unbekannte Plattform: {', '.join(unknown)}")
        raw["disabled_platforms"] = sorted({str(key) for key in raw["disabled_platforms"]})
    unset = {}
    for field in BRANDING_SECRET_FIELDS:
        if raw.pop(f"clear_{field}", False):
            unset[field] = ""
    updates = {k: v for k, v in raw.items() if v is not None or k in nullable_fields}
    for field in BRANDING_SECRET_FIELDS:
        if updates.get(field):
            updates[field] = encrypt_secret(updates[field])
        elif field in updates:
            updates.pop(field)   # leer gelassen heißt: das gespeicherte Geheimnis behalten
    _sync_legacy_social_fields(updates)
    current = await db.settings.find_one({"id": "branding"}, {"_id": 0}) or {}
    changed_fields = _changed_setting_fields(current, updates, unset)
    if not changed_fields:
        return current or {"ok": True, "changed": False}
    updates["updated_at"] = now_utc().isoformat()
    if set(changed_fields) & PUBLIC_LEGAL_SOURCE_FIELDS:
        updates["legal_updated_at"] = updates["updated_at"]
    operation = {"$set": updates, "$setOnInsert": {"id": "branding"}}
    if unset:
        operation["$unset"] = unset
    await db.settings.update_one({"id": "branding"}, operation, upsert=True)
    if "twitch_client_secret" in unset:
        await db.settings.delete_one({"id": "twitch_app_token"})
    await _audit_settings_change(db, "settings.branding.update", "branding", me["id"], changed_fields)
    notes = None
    if set(changed_fields) & brand_logos.TRIGGER_FIELDS:
        notes = await _derive_brand_logos(db, me)
    saved = await db.settings.find_one({"id": "branding"}, {"_id": 0})
    if not saved:
        return {"ok": True}
    result = _hide_branding_secrets(saved)
    if notes:
        result["brand_auto_notes"] = notes
    return result


async def _derive_brand_logos(db, me: dict, *, force: bool = False) -> list[str]:
    """Logo-Paar plus Maskottchen (#2073): leitet Hell-Variante, Favicons, QR-Logo und Teilen-Banner ab, legt die
    Dateien wie Uploads ab (Medienliste) und setzt nur Felder, die automatisch sind - eigene Dateien bleiben."""
    import asyncio

    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0}) or {}
    result = await asyncio.to_thread(brand_logos.derive, branding, force=force)
    stamp = now_utc().isoformat()
    for item in result["files"]:
        await db.media_uploads.insert_one({
            "id": new_id(), "filename": item["path"].name, "url": item["url"], "size": item["size"],
            "original_size": item["size"], "width": item["width"], "height": item["height"],
            "original_width": item["width"], "original_height": item["height"],
            "original_filename": item["original_filename"], "mime": item["mime"], "ext": item["ext"],
            "media_type": "image", "owner_id": me.get("id"), "owner_role": me.get("role"), "media_scope": "branding",
            "created_at": stamp, "updated_at": stamp,
        })
    updates = result["updates"]
    if updates:
        await db.settings.update_one({"id": "branding"}, {"$set": {**updates, "updated_at": stamp},
                                                          "$setOnInsert": {"id": "branding"}}, upsert=True)
        changed = [key for key in updates if key in brand_logos.AUTO_FIELDS]
        if changed:
            await _audit_settings_change(db, "settings.branding.derive", "branding", me["id"], changed)
    return result["notes"]


@settings_router.post("/branding/logos/derive")
async def derive_brand_logos(me: dict = Depends(require_club_admin())):
    """Alles Automatische aus Logo und Maskottchen neu erzeugen (#2073) - eigene Dateien bleiben."""
    db = get_db()
    notes = await _derive_brand_logos(db, me, force=True)
    saved = await db.settings.find_one({"id": "branding"}, {"_id": 0}) or {}
    return {**_hide_branding_secrets(saved), "brand_auto_notes": notes}


# Vereinsdaten für den Vorstand (#2125, erster Teil von #1368): Stammdaten und Kontakt pflegt die Vereinsverwaltung - in denselben
# Feldern wie System, nichts doppelt. Rechtstexte, Hosting und Preisturniere liest sie nur (rechtliche Folgen); Branding, Geheimnisse
# und alles andere bleiben ihr verborgen.
CLUB_DATA_READ_ONLY = ("hosting_provider", "hosting_country", "vat_number", "tournament_terms_url", "paid_tournaments_enabled",
                       "imprint", "privacy_policy", "legal_extra", "privacy_extra", "terms_of_use", "legal_from_dolibarr")


class ClubDataUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    legal_name: Optional[str] = Field(default=None, max_length=300)
    legal_form: Optional[str] = Field(default=None, max_length=300)
    zvr_number: Optional[str] = Field(default=None, max_length=100)
    street_address: Optional[str] = Field(default=None, max_length=300)
    address_extra: Optional[str] = Field(default=None, max_length=300)
    postal_code: Optional[str] = Field(default=None, max_length=40)
    city: Optional[str] = Field(default=None, max_length=200)
    state: Optional[str] = Field(default=None, max_length=200)
    country: Optional[str] = Field(default=None, max_length=200)
    registered_seat: Optional[str] = Field(default=None, max_length=200)
    register_authority: Optional[str] = Field(default=None, max_length=300)
    representative_name: Optional[str] = Field(default=None, max_length=200)
    representative_role: Optional[str] = Field(default=None, max_length=200)
    content_responsible: Optional[str] = Field(default=None, max_length=200)
    phone: Optional[str] = Field(default=None, max_length=100)
    privacy_contact_email: Optional[str] = Field(default=None, max_length=300)


def _club_data_view(branding: dict) -> dict:
    return {key: branding.get(key) for key in (*ClubDataUpdate.model_fields, *CLUB_DATA_READ_ONLY) if key in branding}


@settings_router.get("/club-data")
async def get_club_data(response: Response, me: dict = Depends(require_area("club", "system"))):
    response.headers["Cache-Control"] = "no-store"
    return _club_data_view((await get_db().settings.find_one({"id": "branding"}, {"_id": 0})) or {})


@settings_router.put("/club-data")
async def update_club_data(body: ClubDataUpdate, me: dict = Depends(require_area("club", "system"))):
    db = get_db()
    updates = body.model_dump(exclude_unset=True)
    current = await db.settings.find_one({"id": "branding"}, {"_id": 0}) or {}
    changed_fields = _changed_setting_fields(current, updates)
    if not changed_fields:
        return _club_data_view(current)
    updates["updated_at"] = now_utc().isoformat()
    if set(changed_fields) & PUBLIC_LEGAL_SOURCE_FIELDS:
        updates["legal_updated_at"] = updates["updated_at"]
    await db.settings.update_one({"id": "branding"}, {"$set": updates, "$setOnInsert": {"id": "branding"}}, upsert=True)
    await _audit_settings_change(db, "settings.club_data.update", "branding", me["id"], changed_fields)
    return _club_data_view(await db.settings.find_one({"id": "branding"}, {"_id": 0}) or {})


@settings_router.post("/branding/favicon/universal")
async def generate_universal_favicon(me: dict = Depends(require_club_admin())):
    """Standard-Favicon, das auf hell und dunkel trägt (#229): das weiße Logo auf einem Kreis in der Akzentfarbe.

    Browser ohne Hell/Dunkel-Erkennung und der Home-Bildschirm nehmen nur den Standard; beim Verein
    war das die weiße Fassung. Erzeugt wird aus der dunklen Fassung (Favicon dunkel, Maskottchen,
    dunkles Logo), abgelegt wie ein Upload und als ``favicon_url`` gespeichert."""
    from services import brand_favicon
    from services.image_variants import schedule_variants
    db = get_db()
    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0}) or {}
    source = brand_favicon.pick_source(branding)
    path = brand_favicon.asset_path(source)
    if path is None:
        raise HTTPException(400, "Kein Bild für den Kreis gefunden – bitte zuerst ein Favicon für den dunklen Modus oder ein Maskottchen hochladen.")
    try:
        data = brand_favicon.universal_favicon_png(path.read_bytes(), brand_or_default(branding.get("primary_color")))
    except Exception as exc:
        raise HTTPException(400, f"Das Bild ließ sich nicht lesen: {exc}")
    url, stored = brand_favicon.store_png(data)
    schedule_variants(stored)
    stamp = now_utc().isoformat()
    await db.media_uploads.insert_one({
        "id": new_id(), "filename": stored.name, "url": url, "size": len(data), "original_size": len(data),
        "width": brand_favicon.SIZE, "height": brand_favicon.SIZE, "original_width": brand_favicon.SIZE, "original_height": brand_favicon.SIZE,
        "original_filename": "favicon-universal.png", "mime": "image/png", "ext": "png", "media_type": "image",
        "owner_id": me.get("id"), "owner_role": me.get("role"), "media_scope": "branding",
        "created_at": stamp, "updated_at": stamp,
    })
    await db.settings.update_one({"id": "branding"}, {"$set": {"favicon_url": url, "updated_at": stamp}, "$setOnInsert": {"id": "branding"}}, upsert=True)
    await _audit_settings_change(db, "settings.branding.update", "branding", me["id"], ["favicon_url"])
    return {"favicon_url": url, "source": source, "color": brand_or_default(branding.get("primary_color"))}


@settings_router.get("/auth")
async def get_auth_settings(response: Response, me: dict = Depends(require_super())):
    """Central login & Google configuration for the admin area."""
    response.headers["Cache-Control"] = "no-store"
    db = get_db()
    return await load_auth_settings(db)


@settings_router.put("/auth")
async def update_auth_settings(body: AuthSettings, me: dict = Depends(require_super())):
    db = get_db()
    raw = body.model_dump(exclude_unset=True)
    updates = {k: v for k, v in raw.items() if isinstance(v, bool)}
    limit_updates, problem = validate_limit_updates(raw)
    if problem:
        raise HTTPException(400, problem)
    if limit_updates:
        current_auth = await load_auth_settings(db)
        window = {key: limit_updates.get(key, current_auth[key]) for key in ("event_limits_from", "event_limits_until")}
        problem = validate_event_window(parse_window_time(window["event_limits_from"]), parse_window_time(window["event_limits_until"]))
        if problem:
            raise HTTPException(400, problem)
        updates.update(limit_updates)
    if "google_client_id" in raw:
        client_id = str(raw.get("google_client_id") or "").strip()
        if client_id and not is_google_client_id(client_id):
            raise HTTPException(400, "Ungültige Google Web Client ID.")
        updates["google_client_id"] = client_id
        if not client_id:
            updates.update({
                "google_login_enabled": False,
                "google_registration_enabled": False,
                "google_linking_enabled": False,
            })
    if updates.get("enforce_admin_mfa") is True and not (me.get("mfa_enabled") and me.get("auth_mfa_verified")):
        # Sonst sperrt sich der Superadmin selbst aus: mit der Pflicht geht diese Seite nur noch mit 2FA (#2954).
        raise HTTPException(400, "Die Pflicht lässt sich nur mit eingerichteter und bestätigter Zwei-Faktor-Anmeldung einschalten.")
    if not updates:
        return await load_auth_settings(db)
    current = await db.settings.find_one({"id": "auth"}, {"_id": 0}) or {}
    changed_fields = _changed_setting_fields(current, updates)
    if not changed_fields:
        return await load_auth_settings(db)
    updates["updated_at"] = now_utc().isoformat()
    await db.settings.update_one(
        {"id": "auth"}, {"$set": updates, "$setOnInsert": {"id": "auth"}}, upsert=True,
    )
    await _audit_settings_change(db, "settings.auth.update", "auth", me["id"], changed_fields)
    if "enforce_admin_mfa" in changed_fields:
        from services.admin_mfa_policy import refresh as refresh_admin_mfa_policy

        await refresh_admin_mfa_policy(db, force=True)
    return await load_auth_settings(db)


@settings_router.post("/auth/google/test")
async def test_google_auth_settings(me: dict = Depends(require_super())):
    """Validate the stored client shape and Google's discovery availability."""
    db = get_db()
    settings = await load_auth_settings(db)
    if not settings["google_configured"]:
        raise HTTPException(400, "Bitte zuerst eine gültige Google Web Client ID speichern.")
    provider_available = False
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            response = await client.get("https://accounts.google.com/.well-known/openid-configuration")
            provider_available = response.status_code == 200 and bool(response.json().get("jwks_uri"))
    except (httpx.HTTPError, ValueError):
        provider_available = False
    return {
        "ok": provider_available,
        "configured": True,
        "provider_available": provider_available,
        "expected_origin": os.environ.get("FRONTEND_URL", "").rstrip("/"),
        "message": "Google ist erreichbar. Bitte den Anmeldebutton zusätzlich mit einem Testkonto prüfen." if provider_available else "Google ist derzeit nicht erreichbar.",
    }


@settings_router.post("/indexnow/submit")
async def submit_indexnow(body: IndexNowSubmitBody, me: dict = Depends(require_club_admin())):
    db = get_db()
    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0}) or {}
    key = (branding.get("indexnow_key") or "").strip()
    if not key:
        raise HTTPException(400, "IndexNow-Key fehlt. Bitte im Branding hinterlegen.")
    domain = (branding.get("domain") or "https://lionsquad.at").strip().rstrip("/")
    if not domain.startswith(("http://", "https://")):
        domain = "https://" + domain
    host = domain.replace("https://", "").replace("http://", "").split("/")[0]
    urls = body.urls or [domain, f"{domain}/sitemap.xml"]
    urls = [u if str(u).startswith(("http://", "https://")) else f"{domain}/{str(u).lstrip('/')}" for u in urls]
    payload = {
        "host": host,
        "key": key,
        "keyLocation": f"{domain}/indexnow-key.txt",
        "urlList": urls[:100],
    }
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.post("https://api.indexnow.org/indexnow", json=payload)
    if r.status_code >= 400:
        raise HTTPException(r.status_code, f"IndexNow fehlgeschlagen: {r.text[:300]}")
    return {"ok": True, "submitted": len(payload["urlList"]), "status": r.status_code}


@settings_router.get("/indexnow-key.txt")
async def indexnow_key_file():
    db = get_db()
    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0}) or {}
    key = (branding.get("indexnow_key") or "").strip()
    if not key:
        raise HTTPException(404, "IndexNow-Key nicht gesetzt")
    return Response(content=key, media_type="text/plain")


# „/email/logs“ entfernt (#1418, nach Codex-Prüfung): das Web nutzte die Liste nicht mehr, sie gab Empfänger ungekürzt
# aus. Den Versand je Mail zeigt „Betrieb & Logs → Ereignisse“, Quelle E-Mail.


# ---- Discord: Meldungen über den Bot (#566) ----
@settings_router.get("/discord")
async def get_discord(me: dict = Depends(require_club_admin())):
    db = get_db()
    s = await db.settings.find_one({"id": "discord"}, {"_id": 0}) or {}
    for legacy in ("webhook_url", "ops_webhook_url", "username", "avatar_url", "targets"):
        s.pop(legacy, None)
    # Kanäle je Ziel und Schalter je Ereignis (#300, #566).
    from discord_service import EVENTS, TARGETS, event_enabled, event_field, target_status
    stored_channels = s.get("channels") if isinstance(s.get("channels"), dict) else {}
    s["channels"] = {name: str(stored_channels.get(name) or "").strip() for name in TARGETS}
    s["configured"] = any(s["channels"].values())
    stored_events = s.get("events") or {}
    switches = {key: stored_events.get(event_field(key)) for key in EVENTS}
    # Routing je Ereignis (#627): Regel, Vorgabe und „geht an: …“ mit einem Spielserver als Beispiel.
    from discord_service import TARGET_LABELS
    from services import discord_routing
    stored_routing = s.get("routing") or {}
    routing_cfg = {"routing": {key: stored_routing.get(event_field(key)) for key in EVENTS}}
    stored_pings = s.get("pings") or {}
    example = await discord_routing.routing_example(db)
    s["events"] = []
    for key, spec in EVENTS.items():
        rule = discord_routing.rule_for(routing_cfg, key)
        s["events"].append({"key": key, "label": spec["label"], "target": spec["target"], "enabled": event_enabled({"events": switches}, key),
                            "routable": discord_routing.routable(key), "routing": rule, "routing_default": discord_routing.default_rule(key),
                            # Spiel-Rolle anpingen (#629): nur mit Spielbezug, von Anfang an aus.
                            "ping": discord_routing.routable(key) and bool(stored_pings.get(event_field(key))),
                            "routing_preview": discord_routing.preview_text(rule, TARGET_LABELS.get(spec["target"], spec["target"]), example)})
    s["routing"] = {"rules": [{"key": rule, "label": discord_routing.RULE_LABELS[rule]} for rule in discord_routing.RULES], "example": example}
    s["target_status"] = await target_status(db)
    # Discord-Bot (#302): Stand ohne Token.
    from services import discord_bot
    from services.discord_link_pin import link_stats
    # Verknüpfte Konten und „zuletzt verknüpft“ (#2240) - der Bot-Kasten im Admin liest sie hier, nicht unter /bot/status.
    s["bot"] = {**discord_bot.bot_settings(s), **await discord_bot.read_state(db), **await discord_relay.ask(discord_bot.bot, "status"), **await link_stats(db)}
    s["bot"].pop("channels", None)  # die Kanalliste kommt über /discord/channels
    # Löwenrang als Rolle (#2233): Schalter, Vorschau der Rollen und ob der Hauptserver Rollen-Icons kann.
    from services import discord_rank_roles
    main_row = await db.discord_guilds.find_one({"role": "main"}, {"_id": 0, "roles_sync.rank_roles": 1}) or {}
    rank_state = (main_row.get("roles_sync") or {}).get("rank_roles") or {}
    s["rank_roles"] = {"enabled": discord_rank_roles.enabled(s), "icons": rank_state.get("icons"), "missing": rank_state.get("missing") or [],
                       "roles": discord_rank_roles.preview(rank_state.get("icons"))}
    # Live-Einbettungen (#569): je Art Schalter, Kanal, Nachricht, Stand.
    from services.discord_embeds import embeds_status
    s["embeds"] = await embeds_status(db)
    # Discord-Termine (#570): Schalter, letzter Abgleich, Anzahl.
    from services.discord_scheduled import scheduled_status
    s["scheduled_events"] = await scheduled_status(db)
    # Willkommensnachricht (#574): Schalter, Text, Vorschau, Zähler.
    from services.discord_welcome import welcome_status
    s["welcome"] = await welcome_status(db, s)
    # Anmeldung über Discord (#885): Schalter und Zähler.
    from services.discord_registration import status as registration_status
    s["registration"] = await registration_status(db)
    for key in ("bot_token", "bot_enabled", "bot_guild_id", "bot_roles", "bot_count_messages"):
        s.pop(key, None)
    # Tests aus der Vorschau (#583) zählen nicht als Meldung.
    last = await db.email_logs.find_one(
        {"channel": "discord", "test": {"$ne": True}},
        {"_id": 0, "status": 1, "error": 1, "event_key": 1, "created_at": 1},
        sort=[("created_at", -1)],
    )
    if last:
        s["last_status"] = last.get("status")
        s["last_error"] = last.get("error")
        s["last_event_key"] = last.get("event_key")
        s["last_checked_at"] = last.get("created_at")
    return s


@settings_router.put("/discord")
async def update_discord(body: DiscordSettings, me: dict = Depends(require_club_admin())):
    db = get_db()
    updates = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    unset = {}
    # Discord-Bot (#302): Token nur, wenn neu eingetippt; Rollennamen nur die drei bekannten.
    from services.discord_bot import ROLE_KEYS
    if updates.pop("clear_bot_token", False):
        unset["bot_token"] = ""
    if "bot_token" in updates:
        token = str(updates.pop("bot_token") or "").strip()
        if token:
            if len(token) < 40 or " " in token:
                raise HTTPException(400, "Das sieht nicht nach einem Bot-Token aus (Developer Portal → Bot → Reset Token).")
            updates["bot_token"] = encrypt_secret(token)
    if "bot_guild_id" in updates:
        guild_id = str(updates["bot_guild_id"] or "").strip()
        if guild_id and not guild_id.isdigit():
            raise HTTPException(400, "Die Server-ID ist eine Zahl (Discord: Server → Rechtsklick → ID kopieren, Entwicklermodus).")
        updates["bot_guild_id"] = guild_id
    if "bot_roles" in updates:
        roles = updates.pop("bot_roles") or {}
        for key, value in roles.items():
            if key not in ROLE_KEYS:
                raise HTTPException(400, f"Unbekannte Rolle: {key}")
            updates[f"bot_roles.{key}"] = str(value or "").strip()[:100]
    current = await db.settings.find_one({"id": "discord"}, {"_id": 0}) or {}
    from discord_service import EVENTS, TARGETS, channel_id_valid, event_field
    incoming_channels = updates.pop("channels", None)
    if incoming_channels is not None:
        for name, value in incoming_channels.items():
            if name not in TARGETS:
                raise HTTPException(400, f"Unbekanntes Discord-Ziel: {name}")
            channel_id = str(value or "").strip()
            if channel_id and not channel_id_valid(channel_id):
                raise HTTPException(400, "Eine Kanal-ID ist eine Zahl mit 17 bis 20 Stellen (Discord: Rechtsklick auf den Kanal → „Kanal-ID kopieren“, Entwicklermodus).")
            if channel_id:
                updates[f"channels.{name}"] = channel_id
            else:
                unset[f"channels.{name}"] = ""
    incoming_events = updates.pop("events", None)
    if incoming_events is not None:
        for key, value in incoming_events.items():
            if key not in EVENTS:
                raise HTTPException(400, f"Unbekanntes Discord-Ereignis: {key}")
            updates[f"events.{event_field(key)}"] = bool(value)
    # Routing-Regel je Ereignis (#627): nur bei Ereignissen mit Spielbezug; Privates bleibt am Hauptserver.
    incoming_routing = updates.pop("routing", None)
    if incoming_routing is not None:
        from services.discord_routing import RULES, routable
        for key, value in incoming_routing.items():
            if key not in EVENTS:
                raise HTTPException(400, f"Unbekanntes Discord-Ereignis: {key}")
            if value not in RULES:
                raise HTTPException(400, f"Unbekannte Regel: {value}")
            if not routable(key) and value != "main_only":
                raise HTTPException(400, f"„{EVENTS[key]['label']}“ hat keinen Spielbezug oder ist privat – das geht nur an den Hauptserver.")
            updates[f"routing.{event_field(key)}"] = value
    # Spiel-Rolle anpingen (#629): je Ereignis mit Spielbezug ein Schalter - Privates und Meldungen ohne Spiel nie.
    incoming_pings = updates.pop("pings", None)
    if incoming_pings is not None:
        from services.discord_routing import routable as pingable
        for key, value in incoming_pings.items():
            if key not in EVENTS:
                raise HTTPException(400, f"Unbekanntes Discord-Ereignis: {key}")
            if value and not pingable(key):
                raise HTTPException(400, f"„{EVENTS[key]['label']}“ hat keinen Spielbezug oder ist privat – dort wird keine Spiel-Rolle angepingt.")
            updates[f"pings.{event_field(key)}"] = bool(value)
    # Discord-Termine (#570): zwei Schalter.
    incoming_scheduled = updates.pop("scheduled_events", None)
    if incoming_scheduled is not None:
        for key, value in incoming_scheduled.items():
            if key not in ("enabled", "internal") or not isinstance(value, bool):
                raise HTTPException(400, f"Unbekannte Einstellung für Discord-Termine: {key}")
            updates[f"scheduled_events.{key}"] = value
    # Anmeldung über Discord (#885): ein Schalter.
    incoming_registration = updates.pop("registration", None)
    if incoming_registration is not None:
        for key, value in incoming_registration.items():
            if key != "enabled" or not isinstance(value, bool):
                raise HTTPException(400, f"Unbekannte Einstellung für die Anmeldung über Discord: {key}")
            updates["registration.enabled"] = value
    # Willkommensnachricht (#574): Schalter, Text und seit #2785 ein Bild darunter.
    incoming_welcome = updates.pop("welcome", None)
    if incoming_welcome is not None:
        from services.discord_welcome import MAX_TEXT, clean_image
        for key, value in incoming_welcome.items():
            if key == "enabled" and isinstance(value, bool):
                updates["welcome.enabled"] = value
            elif key == "text" and isinstance(value, str):
                text = value.strip()
                if len(text) > MAX_TEXT:
                    raise HTTPException(400, f"Die Willkommensnachricht ist zu lang – höchstens {MAX_TEXT} Zeichen.")
                updates["welcome.text"] = text
            elif key == "image" and isinstance(value, str):
                image = clean_image(value)
                if value.strip() and not image:
                    raise HTTPException(400, "Das Bild braucht eine volle Adresse mit https:// oder einen Pfad der Website wie /api/static/….")
                updates["welcome.image"] = image
            else:
                raise HTTPException(400, f"Unbekannte Einstellung für die Willkommensnachricht: {key}")
    # Live-Einbettungen (#569): Schalter und Kanal je Art; ein neuer Kanal heißt eine neue Nachricht.
    incoming_embeds = updates.pop("embeds", None)
    if incoming_embeds is not None:
        from services.discord_embeds import KINDS
        for kind, patch in incoming_embeds.items():
            if kind not in KINDS or not isinstance(patch, dict):
                raise HTTPException(400, f"Unbekannte Einbettung: {kind}")
            if "enabled" in patch:
                updates[f"embeds.{kind}.enabled"] = bool(patch["enabled"])
            if "channel_id" in patch:
                channel_id = str(patch.get("channel_id") or "").strip()
                if channel_id and not channel_id_valid(channel_id):
                    raise HTTPException(400, "Eine Kanal-ID ist eine Zahl mit 17 bis 20 Stellen (Discord: Rechtsklick auf den Kanal → „Kanal-ID kopieren“, Entwicklermodus).")
                previous = str(((current.get("embeds") or {}).get(kind) or {}).get("channel_id") or "")
                if channel_id:
                    updates[f"embeds.{kind}.channel_id"] = channel_id
                else:
                    unset[f"embeds.{kind}.channel_id"] = ""
                if channel_id != previous:
                    for field in ("message_id", "hash", "posted_at", "updated_at", "error"):
                        unset[f"embeds.{kind}.{field}"] = ""
    flat_current = dict(current)
    for name, value in (current.get("channels") or {}).items():
        flat_current[f"channels.{name}"] = value
    for key, value in (current.get("events") or {}).items():
        flat_current[f"events.{key}"] = value
    for key, value in (current.get("routing") or {}).items():
        flat_current[f"routing.{key}"] = value
    for key, value in (current.get("pings") or {}).items():
        flat_current[f"pings.{key}"] = value
    for key, value in (current.get("bot_roles") or {}).items():
        flat_current[f"bot_roles.{key}"] = value
    for kind, state in (current.get("embeds") or {}).items():
        for key, value in (state or {}).items():
            flat_current[f"embeds.{kind}.{key}"] = value
    for key, value in (current.get("scheduled_events") or {}).items():
        flat_current[f"scheduled_events.{key}"] = value
    for key, value in (current.get("welcome") or {}).items():
        flat_current[f"welcome.{key}"] = value
    current = flat_current
    changed_fields = _changed_setting_fields(current, updates, unset)
    if not changed_fields:
        return {"ok": True, "changed": False}
    updates["updated_at"] = now_utc().isoformat()
    op = {"$set": updates, "$setOnInsert": {"id": "discord"}}
    if unset:
        op["$unset"] = unset
    await db.settings.update_one(
        {"id": "discord"}, op, upsert=True,
    )
    await _audit_settings_change(db, "settings.discord.update", "discord", me["id"], changed_fields)
    # Mehrere Server (#625): die „Kanäle je Zweck“ sind die des Hauptservers - in seinen Eintrag spiegeln.
    if any(field.startswith("channels.") for field in changed_fields):
        from services.discord_guilds import mirror_main_channels
        await mirror_main_channels(db)
    # Bot-Einstellungen geändert (#302): neu verbinden oder anhalten - ohne Neustart des Servers.
    if any(field.startswith("bot_") for field in changed_fields):
        try:
            from services.discord_bot import bot as discord_bot
            await discord_bot.apply_settings()
        except Exception as exc:
            logging.getLogger("tls.discord.bot").warning("[discord-bot] Neustart nach Einstellung: %s", exc)
    elif "rank_roles" in changed_fields:
        # Löwenrang als Rolle (#2233): gleich abgleichen statt neu verbinden.
        from services.discord_rank_refresh import refresh_soon
        refresh_soon()
    return {"ok": True, "changed": True}


# ---- YouTube → News (#578) ----
@settings_router.get("/youtube")
async def get_youtube(me: dict = Depends(require_club_admin())):
    from services import youtube_feed
    return await youtube_feed.status(get_db())


@settings_router.put("/youtube")
async def update_youtube(body: YoutubeFeedSettings, me: dict = Depends(require_club_admin())):
    from services import youtube_feed
    db = get_db()
    updates = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    unset = {}
    if "channel_url" in updates:
        url = str(updates["channel_url"] or "").strip()
        if url and not youtube_feed.is_youtube_url(url):
            raise HTTPException(400, "Das ist keine YouTube-Adresse – erwartet wird etwa https://www.youtube.com/@Vereinskanal.")
        updates["channel_url"] = url
        # Neue Adresse = die gemerkte Kanal-ID gilt nicht mehr; der nächste Abruf ermittelt sie neu.
        unset.update({"channel_id": "", "channel_id_for": ""})
    current = await db.settings.find_one({"id": youtube_feed.SETTINGS_ID}, {"_id": 0}) or {}
    changed_fields = _changed_setting_fields(current, updates, unset)
    if changed_fields:
        updates["updated_at"] = now_utc().isoformat()
        op = {"$set": updates, "$setOnInsert": {"id": youtube_feed.SETTINGS_ID}}
        if unset:
            op["$unset"] = unset
        await db.settings.update_one({"id": youtube_feed.SETTINGS_ID}, op, upsert=True)
        await _audit_settings_change(db, "settings.youtube.update", "youtube", me["id"], changed_fields)
    return await youtube_feed.status(db)


@settings_router.post("/youtube/fetch")
async def fetch_youtube(me: dict = Depends(require_club_admin())):
    """„Jetzt abrufen“: den Feed sofort holen - auch bei ausgeschaltetem Abruf, damit der erste Abruf bewusst passiert."""
    from services import youtube_feed
    db = get_db()
    result = await youtube_feed.sync(db, force=True)
    return {**(await youtube_feed.status(db)), "result": result}


# ---- Jahreszeiten (#632) ----
@settings_router.get("/seasons")
async def get_seasons(me: dict = Depends(require_club_admin())):
    from routes.seasons_routes import load_context
    from services import seasons, weather
    db = get_db()
    stored, founded = await load_context(db)
    cache, location = await weather.load(db)
    return seasons.admin_view(stored, founded=founded, weather=weather.current(cache, location))


@settings_router.put("/seasons")
async def update_seasons(body: SeasonsSettings, me: dict = Depends(require_club_admin())):
    from routes.seasons_routes import load_context
    from services import seasons
    db = get_db()
    stored, founded = await load_context(db)
    current = seasons.merge_settings(stored)
    changed_fields: list[str] = []
    updates: dict = {}
    if body.enabled is not None and body.enabled != current["enabled"]:
        updates["enabled"] = body.enabled
        changed_fields.append("enabled")
    for key, patch in (body.seasons or {}).items():
        if key not in seasons.SEASONS:
            raise HTTPException(400, f"Diese Saison gibt es nicht: {key}")
        cfg = dict(current["seasons"][key])
        cfg["texts"] = dict(cfg["texts"])
        data = patch.model_dump(exclude_unset=True)
        if "until" in data:
            until = str(data["until"] or "").strip()
            if until and seasons._parse_until(until) is None:
                raise HTTPException(400, "„Bis“ braucht ein Datum mit Uhrzeit, etwa 2026-10-31T23:59.")
            data["until"] = until or None
        if "texts" in data:
            for name, value in (data.pop("texts") or {}).items():
                if name not in cfg["texts"]:
                    raise HTTPException(400, f"Diesen Text gibt es bei „{seasons.SEASONS[key]['label']}“ nicht: {name}")
                cleaned = str(value or "").strip()[:200]
                cfg["texts"][name] = cleaned or seasons.SEASONS[key]["texts"][name]
        if "channels" in data:
            data["channels"] = [c for c in seasons.supported_channels(key) if c in (data["channels"] or [])]
        for name, value in data.items():
            if value is not None or name == "until":
                cfg[name] = value
        if cfg != current["seasons"][key]:
            # Was beim Speichern zur Auswahl stand: ein Kanal, der später dazukommt, ist dann an (seasons.stored_channels).
            updates[f"seasons.{key}"] = {**cfg, "channels_known": list(seasons.supported_channels(key))}
            changed_fields.append(f"seasons.{key}")
    if body.location is not None:
        if not (-90 <= body.location.lat <= 90 and -180 <= body.location.lon <= 180):
            raise HTTPException(400, "Breite muss zwischen -90 und 90 liegen, Länge zwischen -180 und 180.")
        location = {"lat": round(body.location.lat, 4), "lon": round(body.location.lon, 4),
                    "name": str(body.location.name or "").strip()[:60] or seasons.DEFAULT_LOCATION["name"]}
        if location != current["location"]:
            updates["location"] = location
            changed_fields.append("location")
    if updates:
        updates["updated_at"] = now_utc().isoformat()
        await db.settings.update_one({"id": seasons.SETTINGS_ID}, {"$set": updates, "$setOnInsert": {"id": seasons.SETTINGS_ID}}, upsert=True)
        await _audit_settings_change(db, "settings.seasons.update", "seasons", me["id"], changed_fields)
    from services import weather
    stored, founded = await load_context(db)
    cache, location = await weather.load(db)
    return seasons.admin_view(stored, founded=founded, weather=weather.current(cache, location))


@settings_router.post("/seasons/weather/refresh")
async def refresh_seasons_weather(me: dict = Depends(require_club_admin())):
    """Wetter jetzt abrufen (#666) - sonst holt es der Scheduler alle zehn Minuten."""
    from routes.seasons_routes import load_context
    from services import seasons, weather
    db = get_db()
    await weather.refresh(db)
    stored, founded = await load_context(db)
    cache, location = await weather.load(db)
    return seasons.admin_view(stored, founded=founded, weather=weather.current(cache, location))


@settings_router.post("/seasons/{key}/preview")
async def preview_season(key: str, body: SeasonPreviewPayload, me: dict = Depends(require_club_admin())):
    """„Vorschau 60 Sekunden“: ein Token, mit dem nur diese Person die Saison sofort sieht - wahlweise zu
    einer gewählten Zeit (Countdown, Kerzen), ohne dass sich für andere etwas ändert."""
    from services import seasons
    if key not in seasons.SEASONS:
        raise HTTPException(404, "Diese Saison gibt es nicht.")
    at_time = seasons._parse_until(body.at) if body.at else None
    if body.at and at_time is None:
        raise HTTPException(400, "Die Zeit für die Vorschau braucht ein Datum mit Uhrzeit, etwa 2026-12-31T23:59.")
    if at_time is None:
        # Adventkalender und Eiersuche (#963, #964): ohne Angabe ein Tag mitten in der Saison, sonst gäbe es nichts zu sehen.
        at_time = seasons.preview_default_at(key)
    token = seasons.preview_token(key, at_time=at_time)
    return {"token": token, "seconds": seasons.PREVIEW_SECONDS, "key": key, "at": at_time.isoformat() if at_time else None}


# ---- AMP-Panel ----
@settings_router.get("/amp")
async def get_amp(me: dict = Depends(require_club_admin())):
    db = get_db()
    settings = await db.settings.find_one({"id": "amp"}, {"_id": 0}) or {}
    # Das Passwort verlässt den Server nie; die Oberfläche braucht nur zu
    # wissen, ob eines hinterlegt ist.
    settings["configured"] = secret_is_configured(settings.get("password"))
    settings.pop("password", None)
    return settings


@settings_router.put("/amp")
async def update_amp(body: AmpSettings, me: dict = Depends(require_club_admin())):
    db = get_db()
    updates = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    clear_password = bool(updates.pop("clear_password", False))
    unset = {"password": ""} if clear_password else {}

    for key in ("base_url", "username"):
        if key in updates and isinstance(updates[key], str):
            updates[key] = updates[key].strip()
    if updates.get("base_url") and not updates["base_url"].lower().startswith("https://"):
        raise HTTPException(400, "Die AMP-Adresse muss mit https:// beginnen; über http würden Zugangsdaten offen übertragen.")
    if "password" in updates:
        password = str(updates["password"]).strip()
        if password:
            updates["password"] = encrypt_secret(password)
        else:
            updates.pop("password")

    current = await db.settings.find_one({"id": "amp"}, {"_id": 0}) or {}
    # Nur eine neue Adresse: Eine schon gespeicherte darf das Speichern anderer Felder nicht sperren.
    if updates.get("base_url") and updates["base_url"] != (current.get("base_url") or ""):
        from services.outbound_address import outbound_block_reason
        reason = await outbound_block_reason(updates["base_url"])
        if reason:
            raise HTTPException(400, reason)
    # Neue Adresse (#2112): das gespeicherte Passwort gehört zur bisherigen - es geht nur mit neu eingetragenem Passwort.
    if ("base_url" in updates and updates["base_url"] != (current.get("base_url") or "")
            and secret_is_configured(current.get("password")) and "password" not in updates and not clear_password):
        raise HTTPException(400, "Neue Adresse: bitte das Passwort neu eintragen. Das gespeicherte gilt nur für die bisherige Adresse.")
    changed_fields = _changed_setting_fields(current, updates, unset)
    if not changed_fields:
        return {"ok": True, "changed": False}
    updates["updated_at"] = now_utc().isoformat()
    op = {"$set": updates, "$setOnInsert": {"id": "amp"}}
    if unset:
        op["$unset"] = unset
    await db.settings.update_one({"id": "amp"}, op, upsert=True)
    await _audit_settings_change(db, "settings.amp.update", "amp", me["id"], changed_fields)
    return {"ok": True, "changed": True}


@settings_router.post("/amp/test")
async def amp_test(me: dict = Depends(require_club_admin())):
    """Melden, ob die Anmeldung klappt und welche Instanzen das Panel kennt."""
    from services.amp_settings import load_amp_settings
    from services.amp_client import AmpClient, AmpError

    settings = await load_amp_settings()
    if not settings:
        return {"ok": False, "error": "AMP ist nicht konfiguriert."}
    try:
        async with AmpClient(settings["base_url"], settings["username"], settings["password"]) as client:
            instances = await client.instances()
    except AmpError as exc:
        return {"ok": False, "error": str(exc)}
    return {
        "ok": True,
        "instance_count": len(instances),
        "instances": [
            {
                "id": item.get("InstanceID"),
                "name": item.get("FriendlyName") or item.get("InstanceName"),
                "running": bool(item.get("Running")),
            }
            for item in instances
        ],
    }


@settings_router.post("/discord/preview")
async def discord_preview(body: dict, me: dict = Depends(require_area("content", "tournaments", "system"))):
    """So sieht die Meldung aus (#303) - dasselbe Embed wie beim Senden, plus ob und wohin es ginge."""
    from services.discord_announcements import preview
    kind = body.get("kind")
    if kind not in ("news", "event") or not isinstance(body.get("item"), dict):
        raise HTTPException(400, "kind ist „news“ oder „event“, item das Formular.")
    from services.discord_emojis import resolve_message
    from services.discord_runtime import bot

    out = await preview(kind, body["item"])
    # Wie gesendet (#2239): mit den Emojis des Hauptservers - dorthin gehen News und Events.
    out["content"], out["embed"] = resolve_message(out.get("content"), out.get("embed"), await bot.server_emojis())
    return out


@settings_router.post("/discord/welcome/preview")
async def discord_welcome_preview(body: dict, me: dict = Depends(require_club_admin())):
    """Die Willkommensnachricht (#574) mit dem Text aus dem Formular - so kommt sie an."""
    from services.discord_welcome import MAX_TEXT, render, welcome_settings
    cfg = welcome_settings(await get_db().settings.find_one({"id": "discord"}, {"_id": 0, "welcome": 1}))
    text = str((body or {}).get("text") or "").strip()[:MAX_TEXT] or cfg["text"]
    image = (body or {}).get("image")
    return await render(get_db(), text, "Paula", cfg["image"] if not isinstance(image, str) else image)


@settings_router.post("/discord/welcome/test")
async def discord_welcome_test(body: dict, me: dict = Depends(require_club_admin())):
    """„An mich senden“ (#574): als Direktnachricht an das eigene verknüpfte Konto - zählt nicht."""
    from services.discord_welcome import MAX_TEXT, send_test
    image = (body or {}).get("image")
    return await send_test(get_db(), me, str((body or {}).get("text") or "")[:MAX_TEXT], image if isinstance(image, str) else None)


@settings_router.get("/discord/activity-xp")
async def get_discord_activity_xp(me: dict = Depends(require_club_admin())):
    """Aktivität gibt XP (#2237): die Vorgaben, die Vorschläge des Vereins und die Server, die dafür in Frage kommen."""
    from services import discord_xp
    from services.discord_guild_store import COLLECTION
    db = get_db()
    settings = await db.settings.find_one({"id": "discord"}, {"_id": 0, "activity_xp": 1, "bot_count_messages": 1}) or {}
    guilds = await db[COLLECTION].find({"enabled": True, "left_at": {"$in": [None, ""]}}, {"_id": 0, "guild_id": 1, "name": 1, "role": 1}).to_list(100)
    guilds.sort(key=lambda row: (row.get("role") != "main", str(row.get("name") or "").lower()))
    return {**discord_xp.config(settings), "defaults": dict(discord_xp.DEFAULTS), "limits": {k: list(v) for k, v in discord_xp.LIMITS.items()},
            "counting": settings.get("bot_count_messages") is not False, "guilds": guilds}


@settings_router.put("/discord/activity-xp")
async def update_discord_activity_xp(body: dict, me: dict = Depends(require_club_admin())):
    from services import discord_xp
    try:
        updates = discord_xp.validate(body or {})
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    db = get_db()
    if updates:
        await db.settings.update_one({"id": "discord"}, {"$set": {f"activity_xp.{k}": v for k, v in updates.items()}}, upsert=True)
        await _audit_settings_change(db, "settings.discord.activity_xp.update", "discord", me["id"], sorted(updates))
    return await get_discord_activity_xp(me)


@settings_router.post("/discord/resend/{log_id}")
async def discord_resend(log_id: str, me: dict = Depends(require_club_admin())):
    """Eine fehlgeschlagene Meldung noch einmal an dasselbe Ziel (#303)."""
    from discord_service import send_to
    db = get_db()
    entry = await db.email_logs.find_one({"id": log_id, "channel": "discord"}, {"_id": 0})
    if not entry or not entry.get("payload"):
        raise HTTPException(404, "Diese Meldung lässt sich nicht erneut senden.")
    # Atomar „failed → resending“ (#2112): ein zweiter Klick, während die erste Sendung läuft, bekommt 409 statt einer
    # doppelten Meldung. Scheitert das Senden, steht die Meldung wieder auf „failed“.
    claimed = await db.email_logs.update_one({"id": log_id, "channel": "discord", "status": "failed"},
                                             {"$set": {"status": "resending"}})
    if entry.get("status") != "failed" or not claimed.modified_count:
        raise HTTPException(409, "Nur fehlgeschlagene Meldungen lassen sich erneut senden – diese wird gerade oder wurde schon gesendet.")
    payload = entry["payload"]
    # An das Ziel, an das sie ging - nie an ein anderes. Privat bleibt privat.
    # Eine Meldung aus einem Turnier-Thread (#572) geht zurück in diesen Thread.
    try:
        result = await send_to(entry.get("target") or "community", payload.get("title") or "", payload.get("description") or "",
                               color=payload.get("color") or BRAND_INT, url=payload.get("url"), fields=payload.get("fields"),
                               image_url=payload.get("image_url"), event_key=entry.get("event_key") or "custom",
                               thread_id=entry.get("thread_id"), buttons=payload.get("buttons"), guild_id=entry.get("guild_id"),
                               embed=payload.get("embed"), content=payload.get("content"))
    except Exception:
        await db.email_logs.update_one({"id": log_id, "status": "resending"}, {"$set": {"status": "failed"}})
        raise
    if result.get("ok"):
        await db.email_logs.update_one({"id": log_id}, {"$set": {"status": "resent", "resent_at": now_utc().isoformat()}})
    else:
        await db.email_logs.update_one({"id": log_id, "status": "resending"}, {"$set": {"status": "failed"}})
    return result


@settings_router.post("/discord/test")
async def discord_test(target: str = Query(default="community", pattern="^(community|news|events|board|ops|test|members)$"), me: dict = Depends(require_club_admin())):
    """Testmeldung über den Bot in den Kanal des Ziels - privat bleibt privat, ohne Kanal kommt der Grund zurück (#566)."""
    from discord_service import TARGET_LABELS, send_to
    texts = {
        "community": "Diese Nachricht bestätigt, dass der Bot hier schreiben darf. 🦁",
        "ops": "Diese Nachricht bestätigt, dass der Bot im Betriebskanal schreiben darf. Hierher kommen rote Auto-Checks und neue Serverfehler - sonst nichts.",
        "board": "Diese Nachricht bestätigt, dass der Bot im Vorstandskanal schreiben darf. Hierher kommen Mitgliedsanträge und Kontaktanfragen – ohne Namen.",
        "test": "Diese Nachricht bestätigt, dass der Bot im Testkanal schreiben darf. Hierher kommen Probe-Meldungen aus der Vorschau – nie an die Community.",
        "members": ("Diese Nachricht bestätigt, dass der Bot im Mitgliederkanal schreiben darf. Hierher kommen News und Events nur für Mitglieder – "
                    "der Kanal sollte nur für die Rolle „Mitglied“ sichtbar sein."),
    }
    title = "THE LION SQUAD - eSPORTS · Testnachricht" if target == "community" else f"{TARGET_LABELS[target]} · Testnachricht"
    return await send_to(target, title, texts.get(target, "Diese Nachricht bestätigt, dass der Bot in diesem Kanal schreiben darf."), event_key="test")


@settings_router.get("/discord/samples")
async def discord_samples(guild: Optional[str] = Query(default=None), me: dict = Depends(require_club_admin())):
    """Vorschau jeder Meldungsart (#583): Embeds wie im Betrieb, dazu Testkanal und ob „an mich“ geht; mit ``guild`` je
    Server (#625) - die Liste der Server kommt für die Auswahl mit."""
    from discord_service import target_status
    from services.discord_dm import discord_link_id
    from services.discord_samples import GROUPS, public_entries, sample_catalog
    db = get_db()
    test_channel = (await target_status(db)).get("test") or {}
    servers = await db.discord_guilds.find({"left_at": None}, {"_id": 0, "guild_id": 1, "name": 1, "role": 1, "enabled": 1}).to_list(100)
    return {
        "groups": list(GROUPS),
        "guilds": sorted(servers, key=lambda row: (row.get("role") != "main", str(row.get("name") or "").lower())),
        "guild": guild or None,
        "entries": public_entries(await sample_catalog(db, guild)),
        "test_channel": {"configured": bool(test_channel.get("configured")), "channel_name": test_channel.get("channel_name"), "channel_id": test_channel.get("channel_id") or ""},
        "dm": {"linked": bool(await discord_link_id(db, me["id"]))},
    }


@settings_router.post("/discord/samples/{key}/send")
async def discord_sample_send(key: str, via: str = Query(default="test", pattern="^(test|dm)$"), me: dict = Depends(require_club_admin())):
    """Ein Beispiel echt senden: in den Testkanal (nie woandershin) oder als Direktnachricht an mich (#583)."""
    from services.discord_samples import send_sample
    try:
        return await send_sample(key, via, me)
    except KeyError:
        raise HTTPException(404, "Diese Meldungsart gibt es nicht.")


@settings_router.post("/discord/embeds/{kind}/refresh")
async def discord_embed_refresh(kind: str, me: dict = Depends(require_club_admin())):
    """„Jetzt aktualisieren“ (#569): die Einbettung sofort neu schreiben - die Bremse (eine Minute) gilt trotzdem."""
    from services.discord_embeds import KINDS, refresh
    if kind not in KINDS:
        raise HTTPException(404, "Diese Einbettung gibt es nicht.")
    return await refresh(get_db(), kind, force=True)


@settings_router.get("/discord/channels")
async def discord_channels(me: dict = Depends(require_club_admin())):
    """Die Textkanäle des Servers mit dem, was der Bot dort darf - für die Kanalwahl je Ziel (#566)."""
    from services.discord_bot import bot
    return await bot.list_channels()
