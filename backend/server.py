"""THE LION SQUAD - eSPORTS - FastAPI main entry."""
from dotenv import load_dotenv
from pathlib import Path
ROOT = Path(__file__).parent
load_dotenv(ROOT / ".env")

import math
import os
import logging
from urllib.parse import urlparse
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, FileResponse, Response, StreamingResponse
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from services.asgi_layers import BodyRewrite, OnResponseStart, RequestGate
from services.procedure_response_guard import ProcedureGuard
from contextlib import asynccontextmanager

from database import get_db, init_indexes, close_client
from badges import seed_badges
from services.bootstrap import ensure_wiring
from routes.auth_routes import router as auth_router
from routes.passkey_routes import router as passkey_router
from routes.user_routes import router as user_router
from routes.award_routes import router as award_router
from routes.honour_routes import router as honour_router
from routes.team_routes import router as team_router
from routes.team_page_routes import router as team_page_router
from routes.team_admin_routes import router as team_admin_router
from routes.team_day_routes import router as team_day_router
from routes.feedback_routes import router as feedback_router, admin_router as feedback_admin_router
from routes.helper_call_routes import router as helper_call_router
from routes.practice_routes import router as practice_router
from routes.share_routes import router as share_router
from routes.year_review_routes import admin_router as year_review_admin_router, router as year_review_router
from routes.profile_record_routes import router as profile_record_router
from routes.team_level_routes import router as team_level_router
from routes.message_routes import router as message_router
from routes.chat_routes import router as chat_router
from routes.friend_routes import router as friend_router
from routes.moderation_routes import router as moderation_router
from routes.game_routes import router as game_router
from routes.game_map_routes import router as game_map_router
from routes.game_equipment_routes import router as game_equipment_router
from routes.map_pool_routes import router as map_pool_router
from routes.league_routes import admin_router as league_admin_router, router as league_router
from routes.league_roster_routes import admin_router as league_roster_admin_router, me_router as league_roster_me_router
from routes.league_application_routes import admin_router as league_application_admin_router, me_router as league_application_me_router, router as league_application_router
from routes.league_guest_routes import admin_router as league_guest_admin_router, release_router as league_guest_release_router, router as league_guest_router
from routes.league_rules_routes import admin_router as league_rules_admin_router, router as league_rules_router
from routes.league_table_routes import admin_router as league_table_admin_router
from routes.league_late_routes import admin_router as league_late_admin_router
from routes.league_draw_routes import admin_router as league_draw_admin_router
from routes.league_sanction_routes import admin_router as league_sanction_admin_router
from routes.league_final_routes import admin_router as league_final_admin_router
from routes.league_successor_routes import admin_router as league_successor_admin_router
from routes.league_start_right_routes import admin_router as league_start_right_admin_router, me_router as league_start_right_me_router
from routes.league_postseason_routes import admin_router as league_postseason_admin_router
from routes.league_reward_routes import admin_router as league_reward_admin_router, router as league_reward_router
from routes.league_moment_routes import router as league_moment_router
from routes.league_overall_routes import admin_router as league_overall_admin_router, router as league_overall_router
from routes.league_desk_routes import admin_router as league_desk_admin_router
from routes.league_result_rule_routes import admin_router as league_result_rule_admin_router
from routes.league_schedule_routes import admin_router as league_schedule_admin_router, router as league_schedule_router
from routes.league_checkin_routes import admin_router as league_checkin_admin_router, router as league_checkin_router
from routes.league_protest_routes import admin_router as league_protest_admin_router, router as league_protest_router
from routes.league_reminder_routes import admin_router as league_reminder_admin_router
from routes.league_finale_routes import admin_router as league_finale_admin_router
from routes.match_room_routes import router as match_room_router
from routes.league_veto_routes import admin_router as league_veto_admin_router, router as league_veto_router
from routes.league_incident_routes import router as league_incident_router
from routes.league_platform_routes import admin_router as league_platform_admin_router
from routes.league_loadout_routes import router as league_loadout_router
from routes.game_server_routes import router as game_server_router
from routes.access_link_routes import router as access_link_router
from routes.admin_picker_routes import router as admin_picker_router
from routes.tv_routes import router as tv_router
from routes.event_routes import admin_router as event_admin_router, router as event_router
from routes.event_lead_routes import router as event_lead_router
from routes.event_recap_routes import is_private_path as is_private_friends_path, router as event_recap_router
from routes.tournament_routes import router as tournament_router
from routes.tournament_template_routes import router as tournament_template_router
from routes.item_copy_routes import router as item_copy_router
# Hallen- und Aufruf-Tafel mit Event-Schlüssel (#1822) - nutzt den Turnierbaum aus den Turnier-Routen.
from routes.event_display_routes import router as event_display_router
from routes.match_routes import router as match_router
from routes.f1_routes import router as f1_router
from routes.event_program_routes import router as event_program_router
# Abstimmungen am Event (#2612) und Ort-Pläne A/B/C (#2613).
from routes.event_poll_routes import admin_router as event_poll_admin_router, router as event_poll_router
# Getränke-Strichliste am Event (#2616).
from routes.event_tally_routes import admin_router as event_tally_admin_router, overview_router as event_tally_overview_router, router as event_tally_router
# Begleitpersonen mit Namen, Link und Stimme (#2615).
from routes.event_companion_routes import router as event_companion_router
# Dienstplan für Helfer (#2635).
from routes.duty_roster_routes import admin_router as duty_roster_admin_router, overview_router as duty_roster_overview_router, router as duty_roster_router
from routes.duty_roster_routes import shift_set_router as duty_roster_shift_set_router, template_router as duty_roster_template_router
from routes.station_routes import router as station_router
from routes.news_routes import router as news_router
from routes.reference_series_routes import router as reference_series_router
from routes.reference_round_routes import router as reference_round_router
from routes.reference_participant_routes import router as reference_participant_router
from routes.reference_result_routes import router as reference_result_router
from routes.reference_result_image_routes import router as reference_result_image_router
from routes.reference_original_routes import router as reference_original_router
from routes.reference_staff_routes import router as reference_staff_router
from routes.reference_season_close_routes import router as reference_season_close_router
from routes.reference_bundle_routes import router as reference_bundle_router
from routes.reference_adjustment_routes import router as reference_adjustment_router
from routes.reference_series_public_routes import router as reference_series_public_router
from routes.reference_round_page_routes import router as reference_round_page_router
from routes.reference_partner_routes import router as reference_partner_router
from routes.reference_season_table_routes import router as reference_season_table_router
from routes.mobile_routes import router as mobile_router
from routes.web_push_routes import router as web_push_router
from routes.admin_routes import router as admin_router
from routes.review_account_routes import router as review_account_router
from routes.ops_routes import router as ops_router
from routes.dolibarr_routes import admin_router as dolibarr_admin_router, member_router as dolibarr_member_router, public_router as dolibarr_public_router
from routes.admission_routes import router as admission_router
from routes.invoice_routes import router as invoice_router
from routes.member_card_routes import router as member_card_router
from routes.finance_routes import router as finance_router
from routes.shop_admin_routes import router as shop_admin_router
from routes.shop_design_routes import router as shop_design_router
from routes.shop_product_routes import router as shop_product_router
from routes.shop_mockup_routes import router as shop_mockup_router
from routes.shop_gamertag_routes import router as shop_gamertag_router
from routes.shop_print_file_routes import router as shop_print_file_router
from routes import shop_buyer_routes
from routes.shop_catalog_routes import router as shop_catalog_router
from routes.shop_print_template_routes import router as shop_print_template_router
from routes.shop_test_draft_routes import router as shop_test_draft_router
from routes.shop_webhook_routes import router as shop_webhook_router
from routes.shop_legal_routes import router as shop_legal_router
from routes.platform_link_routes import router as platform_link_router
from routes.discord_bot_routes import router as discord_bot_router
from routes.discord_forward_routes import router as discord_forward_router
from routes.discord_guild_routes import router as discord_guild_router
from routes.discord_design_routes import router as discord_design_router
from routes.upload_routes import router as upload_router
from routes.chat_attachment_routes import router as chat_attachment_router
from routes.match_proof_routes import router as match_proof_router
from routes.gallery_submission_routes import router as gallery_submission_router
from routes.sticker_routes import router as sticker_router
from routes.badge_routes import router as badge_router, admin_router as achievement_admin_router
from routes.phase_c_routes import router as phase_c_router
from routes.membership_invitation_routes import router as membership_invitation_router
from routes.phase_ef_routes import (
    streams_router, admin_streams_router,
    admin_emailt_router, admin_discord_router,
    seed_email_templates,
)
from routes.phase_fg_routes import (
    media_router, admin_media_router, nav_router, admin_nav_router, seo_router, seo_meta_router,
    seed_default_nav,
)
from routes.seo_render_routes import router as seo_render_router
from routes.faq_routes import router as faq_router
from routes.member_update_routes import admin_router as member_update_admin_router, router as member_update_router
from routes.penalty_routes import router as penalty_router, admin_router as penalty_admin_router
from routes.membership_routes import router as membership_router
from routes.jersey_number_routes import router as jersey_number_router
from routes.document_routes import router as document_router, account_router as account_document_router
from routes.home_routes import router as home_router
from routes.calendar_routes import router as calendar_router
from routes.seasons_routes import router as seasons_router
from routes.advent_routes import router as advent_router
from routes.easter_routes import router as easter_router
from routes.achievement_signal_routes import router as achievement_signal_router
from routes.onboarding_routes import router as onboarding_router
from routes.loewen_sprung_routes import router as loewen_sprung_router
from routes.username_routes import router as username_router
from services import discord_embeds
from routes.prize_routes import router as prize_router
from routes.setup_routes import router as setup_router, sitemap_router
from routes.contact_board_routes import contact_router, board_router
from routes.ticket_routes import router as ticket_router
from routes.spam_guard_routes import router as spam_guard_router
from routes.sponsoring_routes import router as sponsoring_router
from routes.sponsor_report_routes import router as sponsor_report_router
from routes.news_report_routes import router as news_report_router
from routes.sponsor_reach_routes import router as sponsor_reach_router
from routes.club_stats_routes import router as club_stats_router
from routes.mediadaten_routes import public_router as mediadaten_public_router
from routes.mediadaten_routes import router as mediadaten_router
from routes.club_year_routes import router as club_year_router, public_router as club_year_public_router
from routes.board_dashboard_routes import router as board_dashboard_router
from routes.search_routes import router as search_router
from routes.settings_routes import settings_router
from routes.season_routes import season_router
from routes.widget_routes import widget_router
from routes.dsgvo_routes import dsgvo_router
from routes.export_routes import pdf_router
from routes.print_routes import print_router
from routes.audit_routes import audit_router
from routes.weekly_task_routes import router as weekly_task_router
from services.image_variants import resolve_variant as resolve_image_variant
from services import maintenance, ops_monitor, route_prefilter, share_image_cache, svg_logo
from services.change_events import (
    change_event_stream,
    publish_api_change,
    visibility_scope_for_user,
)
from auth import get_optional_user
from services.csrf import (
    CSRF_EXEMPT_PATHS,
    UNSAFE_METHODS,
    csrf_rejection_detail,
    normalize_origin,
)
from runtime_config import (
    resolve_app_environment,
    trusted_http_hosts,
    validate_runtime_environment,
)
from services.log_safe import SecretPathFilter, UnloggedPathFilter
from services import shop_designs, shop_gallery
from services import shop_gamertag
from services.body_limits import BodySizeLimit
from storage import PUBLIC_UPLOAD_DIR, UPLOAD_DIR, ensure_storage_directories


logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("tls-arena")
# Der persönliche Kalender-Link (#1189) trägt sein Token im Pfad - im Zugriffsprotokoll steht es nur gekürzt.
logging.getLogger("uvicorn.access").addFilter(SecretPathFilter())
# Klicks auf Sponsor-Logos (#1955) erscheinen dort gar nicht - zur Zählung speichern wir keine IP-Adresse (TAB-532).
logging.getLogger("uvicorn.access").addFilter(UnloggedPathFilter())

app_env = resolve_app_environment()
is_production = app_env == "production"


def validate_runtime_env():
    return validate_runtime_environment()


_variant_sweep_task = None
_variant_sweep_stop = None


def _start_variant_sweep() -> None:
    global _variant_sweep_task, _variant_sweep_stop
    import asyncio
    import threading
    from services.image_variants import sweep_variants

    stop = threading.Event()

    async def _run() -> None:
        try:
            removed = await asyncio.to_thread(sweep_variants, UPLOAD_DIR, stop)
            if removed:
                logger.info("[media] %s kaputte Bildfassungen entfernt", removed)
        except Exception as exc:  # noqa: BLE001 - nie den Betrieb gefährden
            logger.warning("[media] Aufräumen der Bildfassungen fehlgeschlagen: %s", type(exc).__name__)

    _variant_sweep_stop = stop
    _variant_sweep_task = asyncio.get_running_loop().create_task(_run())


async def _stop_variant_sweep() -> None:
    """Beim Herunterfahren: Stoppsignal an den Lauf (er hört nach der aktuellen Datei auf) und kurz abwarten."""
    import asyncio

    if _variant_sweep_stop is not None:
        _variant_sweep_stop.set()
    if _variant_sweep_task is not None and not _variant_sweep_task.done():
        try:
            await asyncio.wait_for(asyncio.shield(_variant_sweep_task), timeout=5)
        except Exception:  # noqa: BLE001 - nie das Herunterfahren aufhalten
            logger.warning("[shutdown] Aufräumen der Bildfassungen nicht rechtzeitig beendet")


async def _start_singletons() -> None:
    """Was nur ein Prozess ausführen darf (#1803): Planer und Discord-Bot. Ein Fehler hält den anderen nicht auf."""
    try:
        from services.scheduler import start_scheduler
        start_scheduler()
    except Exception as exc:
        logger.warning(f"[scheduler] failed to start: {exc}")
    try:
        from services.discord_bot import bot as discord_bot
        await discord_bot.start_if_enabled()
    except Exception as exc:
        logger.warning(f"[discord-bot] failed to start: {exc}")
    try:
        # Discord-Aufrufe der anderen Prozesse (#1803 Teil 4): nur der Leader hat die Verbindung und beantwortet sie.
        from services import discord_relay
        from services.discord_bot import bot as discord_bot
        await discord_relay.start_server(get_db, lambda: discord_bot)
    except Exception as exc:  # noqa: BLE001
        logger.warning("[discord-relay] Start fehlgeschlagen type=%s", type(exc).__name__)


async def _stop_singletons() -> None:
    try:
        from services import discord_relay
        await discord_relay.stop_server()
    except Exception:
        logger.warning("[shutdown] Discord-Weiterleitung nicht sauber gestoppt", exc_info=True)
    try:
        from services.discord_bot import bot as discord_bot
        await discord_bot.stop()
    except Exception:
        logger.warning("[shutdown] Discord-Bot nicht sauber gestoppt", exc_info=True)
    try:
        from services.scheduler import stop_scheduler
        stop_scheduler()
    except Exception:
        logger.warning("[shutdown] Planer nicht sauber gestoppt", exc_info=True)


async def _start_change_bus():
    """Änderungsstrom über Prozesse (#1803, services/change_bus.py). Scheitert der Start, läuft der Strom je Prozess."""
    from services import change_bus, change_events

    if not change_bus.enabled():
        return None
    bus = change_bus.ChangeBus(get_db, change_events.accept_bus_event, change_events._clear_scope_cache,
                               change_events.accept_bus_gap)
    try:
        await bus.start()
    except Exception as exc:  # noqa: BLE001 - ohne Bus gilt der Strom nur im eigenen Prozess
        logger.warning("[change-bus] Start fehlgeschlagen type=%s - Änderungsstrom nur in diesem Prozess", type(exc).__name__)
        return None
    change_bus.set_bus(bus)
    return bus


@asynccontextmanager
async def lifespan(app: FastAPI):
    validate_runtime_env()
    ensure_wiring()  # Anmeldungen beim Import (#1420), siehe services/bootstrap.py
    ensure_storage_directories()
    # Kaputte Bildfassungen aus früheren abgebrochenen Schreibvorgängen: nginx würde sie als leeres Bild ausliefern. Läuft im
    # Hintergrund, damit ein großer Upload-Ordner den Start nicht aufhält.
    _start_variant_sweep()
    logger.info("[THE LION SQUAD - eSPORTS] Initializing indexes...")
    await init_indexes()
    # Migrationen (#1006): genau ein Start migriert, jeder andere wartet hier, bis der Stand komplett ist - vorher
    # bedient der Prozess nichts. Zeitlimits und Ablauf: docs/BETRIEB.md, Abschnitt Migrationen beim Start.
    from services.migrations import ensure_migrations
    try:
        applied_migrations = await ensure_migrations(get_db())
    except BaseException:
        # Der Start bricht ab (Zeitlimit, Sperre verloren): das Aufräumen im Hintergrund nicht verwaist zurücklassen.
        await _stop_variant_sweep()
        raise
    for migration in applied_migrations:
        logger.info("[migration] Applied %s: %s", migration["version"], migration["name"])
    # Auto-Checks je Zustand (#2080): einmaliger Nachtrag aus den gespeicherten Läufen, mit Merker.
    from services.ops_checks import safe_backfill_check_episodes
    await safe_backfill_check_episodes(get_db())
    logger.info("[THE LION SQUAD - eSPORTS] Seeding badge catalog...")
    await seed_badges()
    logger.info("[THE LION SQUAD - eSPORTS] Seeding CMS pages + email templates...")
    await seed_email_templates()
    await seed_default_nav()
    # Planer (Phase 8) und Discord-Bot (#302) laufen nur im Leader-Prozess (#1803, services/leader.py): Bei mehreren
    # Workern führt genau einer sie aus. Job-Auswahl und Versandsperre (#1609) prüft der Bot in start_if_enabled selbst.
    election = None
    if os.environ.get("DISABLE_SCHEDULER", "").lower() != "true":
        from services import leader
        election = leader.LeaderElection(get_db, _start_singletons, _stop_singletons)
        leader.set_election(election)
        await election.start()
    bus = await _start_change_bus()
    logger.info("[THE LION SQUAD - eSPORTS] Startup complete.")
    yield
    if bus is not None:
        await bus.stop()
        from services import change_bus
        change_bus.set_bus(None)
    if election is not None:
        await election.stop()
        from services import leader
        leader.set_election(None)
    else:
        await _stop_singletons()
    await _stop_variant_sweep()
    await close_client()


app = FastAPI(
    title="THE LION SQUAD - eSPORTS",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None if is_production else "/docs",
    redoc_url=None if is_production else "/redoc",
    openapi_url=None if is_production else "/openapi.json",
)
# Routen-Matching (#1804): Router, deren Routen den Pfad nicht treffen können, gleich überspringen - gleiches Ergebnis, weniger CPU.
route_prefilter.install()


def _json_safe(value):
    """Nicht-endliche Zahlen (NaN, Infinity) gibt es in JSON nicht - in der Fehlerantwort stehen sie als Text."""
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value


@app.exception_handler(RequestValidationError)
async def request_validation_error(_request: Request, exc: RequestValidationError):
    """Wie FastAPIs eigene Antwort (422 mit ``detail``), auch wenn die Anfrage NaN oder Infinity enthält (#1035):
    solche Werte stehen in der Antwort als Text. ``msg`` steht auf Deutsch (#2119 X1) - die Oberfläche zeigt ihn 1:1."""
    from services.validation_messages import germanize

    return JSONResponse(status_code=422, content={"detail": _json_safe(jsonable_encoder(germanize(exc.errors())))})


# Logos als SVG (#1952): ein SVG nur in Logo-Feldern, die PNG-Fassung eines SVG-Logos bleibt beim Speichern das SVG.
app.add_middleware(svg_logo.SvgFieldGate)
# Druckdateien (#1708): das Limit greift am Eingang, bevor FastAPI das Formular in eine Zwischendatei liest.
app.add_middleware(BodySizeLimit, limits={"/api/admin/shop/designs/upload": shop_designs.upload_body_limit,
                                          # fertige Druckdatei je Fläche (#2069): dieselbe Grenze
                                          "/api/admin/shop/print-files/upload": shop_designs.upload_body_limit,
                                          # Motiv als Paar (#2084): zwei Dateien je Anfrage, je Datei dieselbe Grenze
                                          "/api/admin/shop/designs/upload-pair": shop_designs.pair_body_limit,
                                          "/api/admin/shop/designs/pair-check": shop_designs.pair_body_limit,
                                          # Fotos der Galerie (#1710)
                                          "/api/admin/shop/product-images/upload": shop_gallery.upload_body_limit})
# Gamertag-Druckdatei (#1711): Vorschau, Testdatei und Regeln nehmen nur kleine Anfragen an.
app.add_middleware(BodySizeLimit, limits=shop_gamertag.body_limits())
app.add_middleware(BodySizeLimit, limits=shop_buyer_routes.body_limits())  # Kasse (#1714): nur kleine Anfragen

app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=list(trusted_http_hosts()),
    www_redirect=False,
)


# Schreibpause fürs Backup (#1009, services/maintenance.py): schreibende Anfragen bekommen 503 „gleich wieder da“,
# Lesen läuft weiter. Reine ASGI-Middleware (#2446). Vor CORS angemeldet, also innerhalb davon: auch die 503 trägt die
# CORS-Kopfzeilen - sonst könnte eine andere erlaubte Herkunft (etwa der Upload-Host) die Antwort nicht lesen und die
# Website keinen Hinweis zeigen.
app.add_middleware(maintenance.WritePauseMiddleware)

# CORS: credentials require explicit trusted origins. Open wildcard CORS can be
# enabled only for short-lived local debugging via ALLOW_INSECURE_CORS=true.
cors_origins_env = os.environ.get("CORS_ORIGINS", "").strip()
allow_insecure_cors = os.environ.get("ALLOW_INSECURE_CORS", "").lower() == "true"
if cors_origins_env == "*" and not allow_insecure_cors:
    if is_production:
        raise RuntimeError("CORS_ORIGINS='*' is not allowed in production.")
    logger.warning("[security] Ignoring wildcard CORS_ORIGINS. Set ALLOW_INSECURE_CORS=true for local debugging.")
    cors_origins_env = ""
explicit_origins = [o.strip() for o in cors_origins_env.split(",") if o.strip() and o.strip() != "*"]
frontend_url = os.environ.get("FRONTEND_URL", "").strip()
if frontend_url and frontend_url not in explicit_origins:
    explicit_origins.append(frontend_url)
for origin in list(explicit_origins):
    parsed = urlparse(origin)
    host = (parsed.hostname or "").lower()
    scheme = parsed.scheme or "https"
    if not host or host in {"localhost", "127.0.0.1"}:
        continue
    variants = [host[4:]] if host.startswith("www.") else [f"www.{host}"]
    for variant in variants:
        candidate = f"{scheme}://{variant}"
        if parsed.port:
            candidate += f":{parsed.port}"
        if candidate not in explicit_origins:
            explicit_origins.append(candidate)
if not explicit_origins and not allow_insecure_cors:
    explicit_origins.extend(["http://localhost:3000", "http://127.0.0.1:3000"])
trusted_browser_origins = frozenset(
    origin for value in explicit_origins if (origin := normalize_origin(value))
)

if explicit_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=explicit_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
else:
    if is_production:
        raise RuntimeError("CORS_ORIGINS must be explicit in production.")
    logger.warning("[security] ALLOW_INSECURE_CORS=true - accepting any origin with credentials.")
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=".*",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


# Include all routers
app.include_router(auth_router)
app.include_router(passkey_router)
# Rundgang (#2690): vor den Konto-Routen, damit /api/users/me/onboarding nie an eine Kennung gerät.
app.include_router(onboarding_router)
app.include_router(loewen_sprung_router)
# Benutzername wählen (#2700): ebenso vor den Konto-Routen.
app.include_router(username_router)
app.include_router(user_router)
app.include_router(award_router)
app.include_router(honour_router)
app.include_router(team_level_router)
app.include_router(team_router)
app.include_router(team_page_router)
app.include_router(team_admin_router)
app.include_router(team_day_router)
app.include_router(feedback_router)
app.include_router(feedback_admin_router)
app.include_router(helper_call_router)
app.include_router(practice_router)
app.include_router(share_router)
app.include_router(year_review_router)
app.include_router(year_review_admin_router)
app.include_router(profile_record_router)
app.include_router(message_router)
app.include_router(chat_router)
app.include_router(friend_router)
app.include_router(moderation_router)
app.include_router(game_router)
app.include_router(game_map_router)  # Map-Bibliothek je Spiel (#1616)
app.include_router(game_equipment_router)  # Ausrüstung je Spiel (#2218)
app.include_router(map_pool_router)  # Map-Pools je Wettbewerb (#1616)
app.include_router(league_admin_router)  # Liga verwalten (docs/LIGA.md, #1622)
app.include_router(league_router)  # Liga lesen nach Sichtbarkeit der Season (#1622)
app.include_router(league_roster_admin_router)  # Liga-Kader mit Spiel-ID je Season (#2108)
app.include_router(league_roster_me_router)  # eigene Spiel-ID je laufender Season (#2108)
app.include_router(league_application_admin_router)  # Selbstanmeldung: Eingang der Leitung (#2205)
app.include_router(league_application_me_router)  # Stand der eigenen Co-Teams (#2205)
app.include_router(league_application_router)  # Selbstanmeldung: einreichen, zurückziehen (#2205)
app.include_router(league_guest_admin_router)  # Gastteams: Kennzeichen der Liga-Leitung (#1665)
app.include_router(league_guest_router)  # Gastteams: Verein oder Schule der Teamleitung (#1665)
app.include_router(league_guest_release_router)  # Gastteams: Datenschutzhinweis für Gäste freigeben (#1665, Nr. 1)
app.include_router(league_rules_admin_router)  # Regelwerk pflegen (docs/LIGA.md, #1646)
app.include_router(league_rules_router)  # Regelwerk lesen, PDF, Zustimmung (#1646)
app.include_router(league_table_admin_router)  # Tabelle: Entscheid der Leitung, beide nicht erschienen (#1625)
app.include_router(league_late_admin_router)  # Nachmeldung: Frist verlängern, Spiele nachtragen (#2422)
app.include_router(league_draw_admin_router)  # Los auf mehrere Staffeln einer Liga N (#1623)
app.include_router(league_sanction_admin_router)  # Strafen im Wettbewerb: verhängen, bestätigen, widerrufen, Einspruch (E.3)
app.include_router(league_final_admin_router)  # Saisonabschluss: Cockpit, abschließen, wieder öffnen (F.1, #1645)
app.include_router(league_successor_admin_router)  # Neue Season aus dem Vorgänger mit Auf- und Abstieg (F.2, #1627)
app.include_router(league_start_right_admin_router)  # Startrechte: Einstellung, Übersicht, Zusage eintragen, Nachrücken (F.2a, #1627)
app.include_router(league_start_right_me_router)  # Startrechte: Captain sagt zu bzw. lehnt das Nachrücken ab (F.2a, #1627)
app.include_router(league_postseason_admin_router)  # Playoffs und Relegation aus dem Endstand (F.6, #2404)
app.include_router(league_reward_admin_router)  # Belohnungen je Season und Liga N (F.4, #2214)
app.include_router(league_reward_router)  # Zeremonie und Teilen-Bild der Belohnungen (F.4, #2214)
app.include_router(league_moment_router)  # Saisonende-Moment für Aufstieg, Abstieg und Meister (#1639)
app.include_router(league_overall_admin_router)  # Gesamtwertung über Seasons: Einstellungen, Abschluss, Belohnungen (F.5, #2215)
app.include_router(league_overall_router)  # Gesamtwertung auf der Ligaseite und als PDF (F.5, #2215)
app.include_router(league_desk_admin_router)  # Leitstand der Season: offene Aufgaben, Protokoll, Rundnachricht (E.4)
app.include_router(league_result_rule_admin_router)  # Ergebnisregeln der Season (docs/LIGA.md, C.3, #1617)
app.include_router(league_schedule_admin_router)  # Terminregeln je Season (#2194)
app.include_router(league_loadout_router)  # Sperrliste je Season (#2218)
app.include_router(league_schedule_router)  # Verschiebung am Spiel (#2194)
app.include_router(league_checkin_admin_router)  # Check-in-Regeln je Season (docs/LIGA.md, D.2, #1652)
app.include_router(league_checkin_router)  # Check-in und Start am Spiel (#1652)
app.include_router(league_reminder_admin_router)  # Erinnerungen je Season (docs/LIGA.md, E.5, #1647)
app.include_router(league_finale_admin_router)  # Saisonfinale am TV und Liga im Discord je Season (#1641, #1642)
app.include_router(match_room_router)  # Matchräume im Discord je Liga- und Online-Spiel (#1672)
app.include_router(league_protest_admin_router)  # Proteste je Season: Einstellungen und Eingang (docs/LIGA.md, E.2, #1619)
app.include_router(league_protest_router)  # Beanstandung, Protest, Einspruch und MOSS-Datei am Spiel (#1619, #2297)
app.include_router(league_veto_admin_router)  # Veto-Vorlage je Season (docs/LIGA.md, D.3, #1618)
app.include_router(league_veto_router)  # Veto am Spiel: Zug und Eingriff der Leitung (#1618)
app.include_router(league_incident_router)  # Vorfälle im Spiel: melden, antworten, entscheiden (docs/LIGA.md, D.5, #1619)
app.include_router(league_platform_admin_router)  # Plattform je Season (#2270)
app.include_router(game_server_router)
app.include_router(access_link_router)
app.include_router(admin_picker_router)
app.include_router(tv_router)
app.include_router(event_router)
app.include_router(event_admin_router)
app.include_router(event_lead_router)
app.include_router(event_display_router)
app.include_router(event_recap_router)
app.include_router(tournament_router)
app.include_router(tournament_template_router)
app.include_router(item_copy_router)
app.include_router(event_program_router)
app.include_router(event_poll_router)
app.include_router(event_poll_admin_router)
app.include_router(event_tally_router)
app.include_router(event_tally_admin_router)
app.include_router(event_tally_overview_router)
app.include_router(event_companion_router)
app.include_router(duty_roster_router)
app.include_router(duty_roster_admin_router)
app.include_router(duty_roster_overview_router)
app.include_router(duty_roster_template_router)
app.include_router(duty_roster_shift_set_router)
app.include_router(match_router)
app.include_router(f1_router)
app.include_router(station_router)
app.include_router(news_router)
app.include_router(reference_series_router)
# Externe Serien (#1741): je Paket ein eigener Router (Kalender, Zuordnung, Eintragen, Rechte, öffentlich).
app.include_router(reference_round_router)
app.include_router(reference_participant_router)
app.include_router(reference_result_router)
app.include_router(reference_result_image_router)  # Ergebnis-Bild auslesen (#1756)
app.include_router(reference_original_router)  # Original-Bilder des Veranstalters je Termin (#1933)
app.include_router(reference_staff_router)
app.include_router(reference_season_close_router)  # Saison abschließen (#1750)
app.include_router(reference_bundle_router)  # Referenzen bündeln (#1751)
app.include_router(reference_adjustment_router)  # Anpassungen ±Punkte je Saison (#1960)
app.include_router(reference_series_public_router)
app.include_router(reference_round_page_router)  # Ergebnistabelle je Runde, Statistik, Teamfarben (#1950)
app.include_router(reference_partner_router)  # Partner-Plattform anbinden: Turniertage als Entwurf holen (#1964)
app.include_router(reference_season_table_router)  # Saisontabelle einlesen: Runden als Entwurf nachtragen (#1928)
app.include_router(mobile_router)
# Browser-Benachrichtigungen (#1163): Anmelden und Abmelden eines Browsers.
app.include_router(web_push_router)
app.include_router(admin_router)
# Prüfkonto für die App-Stores (#3146).
app.include_router(review_account_router)
app.include_router(ops_router)
app.include_router(dolibarr_admin_router)
app.include_router(dolibarr_public_router)
app.include_router(dolibarr_member_router)
app.include_router(admission_router)
app.include_router(invoice_router)
app.include_router(member_card_router)
app.include_router(finance_router)
app.include_router(shop_admin_router)  # Shop (#1704): nur Finanzen
app.include_router(shop_design_router)  # Designs und Druckdateien (#1708): nur Finanzen
app.include_router(shop_product_router)  # Produktverwaltung und Katalogabgleich (#1707, #1709): nur Finanzen
app.include_router(shop_mockup_router)  # Mockups (#1710): nur Finanzen
app.include_router(shop_gamertag_router)  # Gamertag-Druckdatei (#1711): nur Finanzen
app.include_router(shop_print_template_router)  # Druckvorlagen und Vorgaben (#2069): nur Finanzen
app.include_router(shop_test_draft_router)  # Testentwurf an Printful (#2062): nur Finanzen, nie bestätigen
app.include_router(shop_legal_router)  # Shop-Rechtstexte als Entwurf (#1702): nur Vorschau für Finanzen
app.include_router(shop_print_file_router)  # Druckdateien für Printful (#1708): bewusst öffentlich, Regel 3
app.include_router(shop_webhook_router)  # Webhooks von Printful (#1720): bewusst öffentlich, Regel 3
app.include_router(shop_buyer_routes.router)  # Käufer (#1714): Anmeldung und Shop-Zugang, Regel 3
app.include_router(shop_catalog_router)  # Shop-Seiten (#1712): Shop-Zugang je Stufe, Regel 3
app.include_router(platform_link_router)
app.include_router(discord_bot_router)
app.include_router(discord_guild_router)
app.include_router(discord_forward_router)
app.include_router(discord_design_router)
app.include_router(settings_router)
app.include_router(season_router)
app.include_router(widget_router)
app.include_router(dsgvo_router)
app.include_router(pdf_router)
app.include_router(print_router)
app.include_router(audit_router)
app.include_router(upload_router)
app.include_router(chat_attachment_router)
app.include_router(match_proof_router)
app.include_router(gallery_submission_router)
app.include_router(sticker_router)
app.include_router(badge_router)
app.include_router(achievement_admin_router)
app.include_router(phase_c_router)
app.include_router(membership_invitation_router)
app.include_router(streams_router)
app.include_router(admin_streams_router)
app.include_router(admin_emailt_router)
app.include_router(admin_discord_router)
app.include_router(media_router)
app.include_router(admin_media_router)
app.include_router(nav_router)
app.include_router(faq_router)
app.include_router(member_update_router)
app.include_router(member_update_admin_router)
app.include_router(admin_nav_router)
app.include_router(seo_router)
app.include_router(seo_meta_router)
app.include_router(seo_render_router)
app.include_router(jersey_number_router)  # vor membership_router: /api/membership/me/jersey-number (#2034)
app.include_router(membership_router)
app.include_router(document_router)
app.include_router(account_document_router)
app.include_router(home_router)
app.include_router(calendar_router)
app.include_router(seasons_router)
app.include_router(advent_router)
app.include_router(easter_router)
app.include_router(achievement_signal_router)
app.include_router(prize_router)
app.include_router(setup_router)
app.include_router(sitemap_router)
app.include_router(contact_router)
app.include_router(ticket_router)  # Tickets im Discord (#2252)
app.include_router(spam_guard_router)  # Spamschutz öffentlicher Formulare (#2067)
app.include_router(board_router)
app.include_router(sponsoring_router)
app.include_router(sponsor_report_router)
app.include_router(news_report_router)
app.include_router(sponsor_reach_router)  # Klicks auf Sponsor-Logos zählen (#1955)
app.include_router(club_stats_router)  # Statistik-Übersicht der Verwaltung (#3090)
app.include_router(mediadaten_router)  # Mediadaten-Blatt (#1956)
app.include_router(mediadaten_public_router)  # Mediadaten-Blatt: öffentlicher Link mit Ablaufdatum
app.include_router(club_year_router)  # Vereinsjahr in Zahlen für die Generalversammlung (#1959)
app.include_router(board_dashboard_router)  # Vorstands-Dashboard und Jahresbericht (#1694)
app.include_router(club_year_public_router)
app.include_router(search_router)
app.include_router(penalty_router)
app.include_router(penalty_admin_router)
app.include_router(weekly_task_router)

# Static uploads: only public media files are served directly. Documents are
# streamed through visibility-aware /api/documents/{id}/download.
from services.media_formats import PUBLIC_MEDIA_EXTS, PUBLIC_MEDIA_TYPES, VIDEO_MEDIA_EXTS
upload_dir = UPLOAD_DIR
public_upload_dir = PUBLIC_UPLOAD_DIR


def _iter_file_range(path: Path, start: int, end: int):
    with path.open("rb") as handle:
        handle.seek(start)
        remaining = end - start + 1
        while remaining > 0:
            chunk = handle.read(min(1024 * 1024, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


@app.get("/api/static/uploads/{filename}")
async def public_upload(filename: str, request: Request, w: int | None = None):
    if "/" in filename or "\\" in filename or ".." in filename or filename.startswith("."):
        raise HTTPException(status_code=400, detail="Invalid filename")
    suffix = Path(filename).suffix.lower()
    if suffix not in PUBLIC_MEDIA_EXTS:
        raise HTTPException(status_code=404, detail="File not found")
    for base in (public_upload_dir, upload_dir):
        path = base / filename
        if path.exists() and path.is_file():
            media_type = PUBLIC_MEDIA_TYPES.get(suffix) or "application/octet-stream"
            headers = {"Accept-Ranges": "bytes", "X-Content-Type-Options": "nosniff"}
            if suffix == ".svg":
                # Logos als SVG (#1952): wird die Datei direkt geöffnet, läuft darin nichts - nur Zeichnen und Stil.
                headers.update(svg_logo.SERVE_HEADERS)
            # Eine Rasterkachel ist rund 400 Pixel breit und bekam bisher das
            # gespeicherte Bild mit bis zu 4096 Pixeln. Die kleinere Fassung
            # entsteht beim ersten Abruf und liegt danach auf der Platte - so
            # wirkt das auch für alles, was längst hochgeladen ist.
            if w is not None:
                variant = resolve_image_variant(path, w)
                if variant is not None:
                    return FileResponse(variant, media_type="image/webp", headers=headers)
            range_header = request.headers.get("range", "")
            if suffix in VIDEO_MEDIA_EXTS and range_header.startswith("bytes="):
                size = path.stat().st_size
                raw_range = range_header.removeprefix("bytes=").split(",", 1)[0].strip()
                start_raw, _, end_raw = raw_range.partition("-")
                try:
                    start = int(start_raw) if start_raw else 0
                    end = int(end_raw) if end_raw else size - 1
                except ValueError:
                    raise HTTPException(status_code=416, detail="Invalid range")
                start = max(0, start)
                end = min(size - 1, end)
                if start > end or start >= size:
                    raise HTTPException(status_code=416, detail="Invalid range")
                headers.update({
                    "Content-Range": f"bytes {start}-{end}/{size}",
                    "Content-Length": str(end - start + 1),
                    "Content-Type": media_type,
                })
                return StreamingResponse(_iter_file_range(path, start, end), status_code=206, media_type=media_type, headers=headers)
            return FileResponse(path, media_type=media_type, headers=headers)
    # Bildprüfung (#415): liegt das Bild in der Quarantäne (Prüfung nötig oder entfernt), sagt es ein Platzhalter
    # statt 404 - ohne Cache, damit ein freigegebenes Bild sofort wieder erscheint (nginx: X-TLS-Placeholder).
    from services.media_scan import placeholder_for
    placeholder = await placeholder_for(get_db(), f"/api/static/uploads/{filename}")
    if placeholder:
        return Response(placeholder, media_type="image/png",
                        headers={"Cache-Control": "no-store", "X-TLS-Placeholder": "1", "X-Content-Type-Options": "nosniff"})
    raise HTTPException(status_code=404, detail="File not found")


@app.get("/uploads/{filename}")
async def legacy_public_upload(filename: str, request: Request, w: int | None = None):
    return await public_upload(filename, request, w=w)




# Die Schichten unten sind reine ASGI-Middlewares (#1804, services/asgi_layers.py) - vorher je eine BaseHTTPMiddleware
# per ``@app.middleware("http")``, mit eigener Task-Gruppe je Anfrage. Reihenfolge unverändert: zuletzt angemeldet = außen.
def csrf_protection(request):
    rejection = csrf_rejection_detail(
        request,
        trusted_browser_origins,
        CSRF_EXEMPT_PATHS,
    )
    if rejection:
        return JSONResponse(status_code=403, content={"detail": rejection})
    return None


app.add_middleware(RequestGate, check=csrf_protection)


# Security headers middleware
async def security_headers(request, status_code: int, headers):
    headers["X-Content-Type-Options"] = "nosniff"
    headers["X-Frame-Options"] = "SAMEORIGIN"
    # Strengere Regel einer Route bleibt stehen: Adressen mit Schlüssel im Pfad (Kalender-Link #1189, Druckdateien
    # #1708) sagen „no-referrer“, sonst ginge der Schlüssel als Referer weiter.
    if "referrer-policy" not in headers:
        headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.url.scheme == "https":
        headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    # Sticker-Bilder des Startpakets ändern sich nie und stehen in jedem Chat
    # dutzendfach - die dürfen im Browser und in der App zwischengespeichert werden. Die Jahreszeiten-
    # Abfrage (#632) setzt ihre Cache-Regel selbst: eine Minute öffentlich, Vorschau ohne Cache. „Discord jetzt“ (#854)
    # steht im Footer jeder Seite und ist für alle gleich (nur Zahlen) - eine Minute öffentlich.
    if request.url.path.startswith("/api/") and not request.url.path.startswith(("/api/stickers/files/", "/api/seasonal/", "/api/home/discord")):
        # Eine Karte, die die Route selbst „private, no-store“ nennt (geheimer Erfolg, #2743), bleibt privat - unten.
        if status_code == 200 and share_image_cache.is_public_share_image(request.url.path) \
                and headers.get("Cache-Control") != "private, no-store":
            # Teilen-Bilder (#1412): öffentlich und für alle gleich - fünf Minuten zwischenspeicherbar. Genau diese
            # Pfade und nur bei Erfolg; alles andere bleibt no-store, auch das private Bild des Jahresrückblicks.
            headers["Cache-Control"] = share_image_cache.CACHE_CONTROL
        elif request.url.path.startswith("/api/calendar") and headers.get("Cache-Control"):
            # Kalender (#1190, Codex-Prüfung #1460): die Route entscheidet selbst - öffentliche Liste, Feed und Dateien
            # kurz zwischenspeicherbar, alles Persönliche „private, no-store“. Ohne eigene Regel (Fehler) gilt no-store.
            pass
        elif request.url.path == "/api/mobile/app-version" and status_code == 200 and headers.get("Cache-Control"):
            # Update-Prüfung der App (#1002): ohne Anmeldung und für alle gleich - die Route erlaubt fünf Minuten
            # öffentlich. Fehler und 429 bleiben no-store.
            pass
        elif headers.get("Cache-Control") == "private, no-store" or is_private_friends_path(request.url.path):
            # Persönliche Antworten (Rückblick mit „Du warst dabei“, Freunde beim Event, #1187/#1188) sagen zusätzlich
            # „private“ - strenger als das bloße no-store, deshalb bleibt es stehen. Die Freunde-Pfade bekommen es immer,
            # auch bei einer Absage vor dem Handler (401 ohne Konto, Codex-Prüfung #1500).
            headers["Cache-Control"] = "private, no-store"
            headers["Pragma"] = "no-cache"
            headers["Expires"] = "0"
        else:
            headers["Cache-Control"] = "no-store"
            headers["Pragma"] = "no-cache"
            headers["Expires"] = "0"


app.add_middleware(OnResponseStart, hook=security_headers)


class RasterLogosForApps(BodyRewrite):
    """Logos als SVG (#1952): Die App kann noch kein SVG. Nur sie (``svg_logo.client_is_app``) und nur bei GET bekommt
    in JSON-Antworten die PNG-Fassung eines hochgeladenen SVG; Antworten auf Änderungen und alle anderen Abrufer
    bekommen die gespeicherte Adresse. Die PNG-Fassung liegt immer neben dem SVG (``<name>.png``)."""

    def wants(self, request) -> bool:
        path = request.url.path
        return (request.method == "GET" and path.startswith("/api/") and not path.startswith("/api/static/")
                and svg_logo.client_is_app(request.headers))

    def wants_response(self, request, headers) -> bool:
        return headers.get("content-type", "").startswith("application/json")

    async def rewrite(self, request, body: bytes) -> bytes:
        return svg_logo.raster_urls_in_bytes(body)


app.add_middleware(RasterLogosForApps)


async def api_change_notifications(request, status_code: int, _headers=None):
    """Meldet eine erfolgreiche Änderung, bevor die Antwort hinausgeht (``OnResponseStart``)."""
    if (
        request.method.upper() in UNSAFE_METHODS
        and request.url.path.startswith("/api/")
        and status_code < 400
    ):
        # Die Meldung nennt das Turnier (#1801) - nachgeschlagen meist aus dem Zwischenspeicher in change_events.
        await publish_api_change(request.method, request.url.path, status_code)
        # Live-Einbettungen (#569): Events, Turniere und Saisons ändern „Nächste Events“ und die Rangliste.
        path = request.url.path
        if path.startswith(("/api/events", "/api/tournaments", "/api/admin/events", "/api/admin/tournaments", "/api/f1")):
            discord_embeds.request_refresh("events")
        if path.startswith(("/api/seasons", "/api/tournaments", "/api/f1", "/api/matches")):
            discord_embeds.request_refresh("ranking")


app.add_middleware(OnResponseStart, hook=api_change_notifications)


# Betriebssicht (#233): unbehandelte Ausnahmen und 5xx-Antworten werden zu
# Fehlergruppen, Anfragen über der Schwelle zu Einträgen unter "Tempo". Die
# Liga-Verfahren (#1619, E.2, Nr. 133/137): Jede JSON-Antwort der API läuft durch den Wächter - Spiele darin tragen ihre Verfahren
# nur für die nicht befangene Leitung ungekürzt. Gilt für jede Route, auch für künftige (services/procedure_response_guard.py).
app.add_middleware(ProcedureGuard)


# Zuletzt angemeldet, also ganz außen: sieht jede Ausnahme der inneren Schichten. Reine ASGI-Middleware (#2446) - sie
# erkennt, wenn der Client die Verbindung getrennt hat, und zählt das nicht als Serverfehler (services/ops_monitor.py).
app.add_middleware(ops_monitor.OpsMonitorMiddleware)


@app.get("/api/")
async def root():
    return {"name": "THE LION SQUAD - eSPORTS", "version": "1.0.0", "status": "running"}


@app.get("/api/health")
async def health():
    return await readiness()


@app.get("/api/health/live")
async def liveness():
    return {"status": "ok", "service": "api"}


@app.get("/api/health/ready")
async def readiness():
    checks = {"database": False, "storage": False, "scheduler": False, "migrations": False}
    try:
        checks["database"] = (await get_db().command("ping")).get("ok") == 1
    except Exception as exc:
        logger.warning("[health] database readiness failed: %s", exc)
    try:
        checks["storage"] = PUBLIC_UPLOAD_DIR.exists() and os.access(PUBLIC_UPLOAD_DIR, os.W_OK)
    except OSError:
        checks["storage"] = False
    scheduler_disabled = os.environ.get("DISABLE_SCHEDULER", "").lower() == "true"
    if scheduler_disabled:
        checks["scheduler"] = True
    else:
        try:
            # Nur der Leader (#1803) betreibt den Planer; die anderen Prozesse sind bereit, solange sie sich bewerben.
            from services import leader
            from services.scheduler_state import get_scheduler_status
            election = leader.status()
            if election["election"] and not election["leader"]:
                checks["scheduler"] = bool(election["running"])
            else:
                checks["scheduler"] = bool(get_scheduler_status().get("running"))
        except Exception:
            checks["scheduler"] = False
    # Bereit erst nach dem Migrationslauf dieses Prozesses (#1006); bewusst offene Migrationen (MigrationIncomplete)
    # halten den Start nicht auf und zählen als abgeschlossen.
    from services.migrations import migration_status, migrations_ready
    checks["migrations"] = migrations_ready()
    ready = all(checks.values())
    payload = {"status": "ok" if ready else "degraded", "checks": checks}
    # Die Antwort ist öffentlich: nur der Zustand des Laufs. Welche Migrationen offen sind, steht im Protokoll.
    payload["migrations"] = {"state": migration_status().get("state")}
    return JSONResponse(payload, status_code=200 if ready else 503)


@app.get("/api/changes/stream")
async def changes_stream(request: Request, user: dict | None = Depends(get_optional_user)):
    return StreamingResponse(
        change_event_stream(request, visibility_scope_for_user(user), (user or {}).get("id")),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-store",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
