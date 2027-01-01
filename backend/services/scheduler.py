"""Phase 8: APScheduler-based background tasks.

Runs recurring jobs in the FastAPI process:
  - mail_queue every 30 seconds
  - match_reminders every 5 minutes
  - tournament_reminders every 60 seconds
  - scheduled_news every 60 seconds
  - prize_expiry every 60 minutes
  - f1_prize_reminders every 5 minutes
  - birthday_greetings every 6 hours
  - spam_digest daily 08:15 Vienna (#2067)
  - game_server_sync every 5 minutes
  - mobile_push_receipts every 5 minutes

Designed to be safe-by-default: every job catches its own exceptions so the
scheduler never crashes the app, and every tick runs on one API replica only.
"""
import logging
from contextlib import suppress
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from services import scheduler_state, wiring
from services.date_text import as_utc

logger = logging.getLogger("tls.scheduler")

_scheduler: AsyncIOScheduler | None = None


def _log_task_failure(task: str, exc: Exception) -> None:
    """Log operational context without persisting exception payloads."""
    logger.error("[scheduler] %s failed type=%s", task, type(exc).__name__)
    # Alarm (#517): ein abgebrochener Job ist ein Betriebsereignis - ohne Nutzdaten, nur Job und Fehlerart.
    try:
        from database import get_db
        from services.ops_alerts import schedule_notify
        schedule_notify(get_db(), "job_failed", f"Hintergrundjob abgebrochen: {task}", f"Fehlerart: {type(exc).__name__}", key=f"job:{task}")
    except Exception as alert_exc:  # noqa: BLE001
        logger.warning("[scheduler] Alarm für %s nicht vorgemerkt type=%s", task, type(alert_exc).__name__)


def scheduler_lock_resource(job_id: str) -> str:
    return f"scheduler:{job_id}"


def _single_replica(job_id: str, runner, lease_seconds: float = 60.0):
    """Let one API replica own each tick of a job.

    ``max_instances`` only guards a single process. A second uvicorn worker or
    a scaled-out container would otherwise send mails, reminders and status
    transitions twice. A busy lease simply means another replica already took
    this tick; the lease expires on its own if that replica dies.
    """
    async def job():
        try:
            from database import get_db
            from services import maintenance
            from services.mutation_lock import MutationLockBusy, MutationLockLost, mutation_lock
            # Schreibpause fürs Backup (#1009), geprüft vor der Sperre - auch die Sperre wäre ein Schreibvorgang.
            # Intervall-Jobs lassen den Takt aus, der nächste holt nach. Tägliche bzw. wöchentliche Jobs (CronTrigger,
            # ``job.catch_up``) warten, bis die Pause vorbei ist - sonst fiele ihr Lauf bis zum nächsten Tag aus.
            if await maintenance.active_state(get_db()):
                if not job.catch_up:
                    logger.info("[scheduler] %s skipped, write pause for backup", job_id)
                    return
                logger.info("[scheduler] %s waits for the end of the write pause", job_id)
                if not await maintenance.wait_until_released(get_db()):
                    logger.warning("[scheduler] %s skipped, write pause did not end in time", job_id)
                    return
            try:
                async with mutation_lock(
                    get_db(),
                    scheduler_lock_resource(job_id),
                    wait_seconds=0.0,
                    lease_seconds=lease_seconds,
                ):
                    await runner()
            except MutationLockLost:
                # Der Lauf wurde abgebrochen, bevor ein anderes Replikat übernehmen konnte (#1040); der nächste Takt holt nach.
                logger.warning("[scheduler] %s stopped, lease lost during the run", job_id)
            except MutationLockBusy:
                logger.debug("[scheduler] %s skipped, lease held by another replica", job_id)
        except Exception as exc:
            _log_task_failure(f"{job_id} lease", exc)

    job.__name__ = f"{job_id}_single_replica"
    job.catch_up = False  # start_scheduler setzt es für CronTrigger-Jobs
    return job


async def _safe_mail_queue():
    try:
        from services.mail_queue import process_mail_queue
        res = await process_mail_queue(batch=20)
        if res.get("processed"):
            logger.info(f"[scheduler] mail_queue {res}")
    except Exception as exc:
        _log_task_failure("mail_queue", exc)


async def _safe_match_reminders():
    try:
        from services.match_reminder import schedule_match_reminders
        res = await schedule_match_reminders()
        if res.get("queued"):
            logger.info(f"[scheduler] match_reminders {res}")
    except Exception as exc:
        _log_task_failure("match_reminders", exc)


async def _safe_tournament_reminders():
    try:
        from services.tournament_reminders import schedule_checkin_reminders
        res = await schedule_checkin_reminders()
        if res.get("queued"):
            logger.info(f"[scheduler] tournament_reminders {res}")
    except Exception as exc:
        _log_task_failure("tournament_reminders", exc)


async def _safe_heat_rebuilds():
    """Lauf-Umbau (#1550): eingereihte Auswertungen nach einem Konflikt nachholen."""
    try:
        from database import get_db
        from services.heat_rebuild import process_pending_heat_rebuilds
        processed = await process_pending_heat_rebuilds(get_db())
        if processed:
            logger.info(f"[scheduler] heat_rebuilds processed={processed}")
    except Exception as exc:
        _log_task_failure("heat_rebuilds", exc)


async def _safe_scheduled_news():
    try:
        from services.news_publish import finalize_due_news
        res = await finalize_due_news()
        if res.get("processed") or res.get("newsletter_queued") or res.get("mentions"):
            logger.info(f"[scheduler] scheduled_news {res}")
    except Exception as exc:
        _log_task_failure("scheduled_news", exc)


async def _safe_achievements_reconcile():
    """Erfolge (#616): nachts alle Aktiven der letzten sieben Tage komplett neu rechnen, Abweichungen ins Protokoll."""
    try:
        from services.achievement_counters import reconcile
        result = await reconcile()
        logger.info(f"[scheduler] achievements_reconcile {result}")
    except Exception as exc:
        _log_task_failure("achievements_reconcile", exc)


async def _safe_google_wallet_sync():
    """Google Wallet (#2692): nachts geänderte Pässe neu schreiben, nach Austritt oder Löschung auf inaktiv setzen."""
    try:
        from services.google_wallet import sync
        result = await sync()
        if result.get("skipped") is None:
            logger.info(f"[scheduler] google_wallet_sync {result}")
    except Exception as exc:
        _log_task_failure("google_wallet_sync", exc)


async def _safe_discord_memberships():
    """Überall dabei (#2338): nachts für alle mit verknüpftem Discord abgleichen, auf welchen Servern sie sind - in
    Gruppen mit Pause; ausgewertet wird nur, wessen Stand sich geändert hat."""
    try:
        from database import get_db
        from services.discord_guilds import sync_all_memberships
        result = await sync_all_memberships(get_db())
        logger.info(f"[scheduler] discord_memberships {result}")
    except Exception as exc:
        _log_task_failure("discord_memberships", exc)


async def _safe_xp_baseline():
    """XP (#617): Konten ohne Erstberechnung nachziehen, 200 je Lauf, bis nichts mehr fehlt."""
    try:
        from services.xp import rebuild_missing
        n = await rebuild_missing(200)
        if n:
            logger.info(f"[scheduler] xp_baseline rebuilt={n}")
    except Exception as exc:
        _log_task_failure("xp_baseline", exc)


async def _safe_seasons_weather():
    """Jahreszeiten (#666): echtes Wetter für den Vereinsort alle zehn Minuten; bei Ausfall bleibt der letzte Stand."""
    try:
        from database import get_db
        from services.weather import refresh
        doc = await refresh(get_db())
        if doc.get("error"):
            logger.info(f"[scheduler] seasons_weather stale: {doc['error']}")
    except Exception as exc:
        _log_task_failure("seasons_weather", exc)


async def _safe_shop_catalog_sync():
    """Shop (#1709): täglich Lager und Einkaufspreise der angebotenen Varianten mit Printful abgleichen - nicht
    Lieferbares sperren, Preisänderungen als Warnung. Ohne Printful-Schlüssel tut der Job nichts; bei Ausfall bleibt
    der letzte Stand mit Datum."""
    try:
        from database import get_db
        from services.shop_catalog_sync import sync_all
        result = await sync_all(get_db())
        if result.get("products"):
            logger.info(f"[scheduler] shop_catalog_sync products={result['products']} failed={result['failed']}")
    except Exception as exc:
        _log_task_failure("shop_catalog_sync", exc)


async def _safe_shop_mockups():
    """Shop (#1710): Warteschlange der Mockups - fertige Aufgaben abholen, neue gedrosselt an Printful schicken. Die
    Gamertag-Mockups der Kasse zuerst (dort wartet jemand), dann die Produkt-Mockups im selben Fenster. Ohne offene
    Aufträge oder ohne Printful-Schlüssel tut der Job nichts."""
    try:
        from database import get_db
        from services import printful_client, shop_buyer_mockups, shop_config, shop_mockups
        db = get_db()
        if not (await shop_buyer_mockups.has_work(db) or await shop_mockups.has_work(db)):
            return
        key = await shop_config.printful_api_key(db)
        if not key:
            return
        client = printful_client.PrintfulClient(key)
        counts = {"buyers": await shop_buyer_mockups.process(db, client),
                  "products": await shop_mockups.process(db, client)}
        if counts["buyers"] or counts["products"]:
            logger.info(f"[scheduler] shop_mockups {counts}")
    except Exception as exc:
        _log_task_failure("shop_mockups", exc)


async def _safe_shop_notices():
    """Shop (#1722): neue Schritte der Bestellungen an Käufer und Finanzen melden - je Ereignis einmal."""
    try:
        from database import get_db
        from services.shop_notifications import send_pending
        counts = await send_pending(get_db())
        if counts["buyer"] or counts["finance"]:
            logger.info(f"[scheduler] shop_notices {counts}")
    except Exception as exc:
        _log_task_failure("shop_notices", exc)


async def _safe_club_shirts():
    """Vereins-T-Shirt beim Erstbeitritt (#2963): bezahlte erste Beitragsrechnungen erkennen, genau einmal bestellen."""
    try:
        from services.club_shirts import sweep
        counts = await sweep()
        if counts.get("ordered") or counts.get("errors"):
            logger.info(f"[scheduler] club_shirts {counts}")
    except Exception as exc:
        _log_task_failure("club_shirts", exc)


async def _safe_shop_payment_reminders():
    """Shop (#1722): Zahlungserinnerung nach den eingefrorenen Tagen (10 und 17) - nie ein automatisches Storno."""
    try:
        from database import get_db
        from services.shop_notifications import send_payment_reminders
        counts = await send_payment_reminders(get_db())
        if counts["sent"]:
            logger.info(f"[scheduler] shop_payment_reminders {counts}")
    except Exception as exc:
        _log_task_failure("shop_payment_reminders", exc)


async def _safe_shop_pair_sweep():
    """Shop (#2084): halbe Motiv-Paare nach einem Absturz aufräumen - alte ``pending``-Versionen samt Dateien, das
    Motiv zurück auf den Stand davor. Nie etwas, auf das eine Bestellung zeigt."""
    try:
        from database import get_db
        from services.shop_motifs import sweep_pending
        await sweep_pending(get_db())
    except Exception as exc:
        _log_task_failure("shop_pair_sweep", exc)


async def _safe_season_rank_snapshots():
    """Erfolge II (#613): täglich der Platz je Person in jeder laufenden Saison - daraus zählt „Aufsteiger“."""
    try:
        from database import get_db
        from services.season_ranks import snapshot_ranks
        n = await snapshot_ranks(get_db())
        if n:
            logger.info(f"[scheduler] season_rank_snapshots written={n}")
    except Exception as exc:
        _log_task_failure("season_rank_snapshots", exc)


async def _safe_achievement_of_week():
    """Erfolge II (#619): montags 08:00 die Freischaltung der Woche festlegen, die am wenigsten Leute haben."""
    try:
        from database import get_db
        from services.achievement_visibility import achievement_of_week
        doc = await achievement_of_week(get_db(), force=True)
        award = doc.get("award") or {}
        logger.info(f"[scheduler] achievement_of_week week={doc.get('week_key')} tier={award.get('tier_code')}")
        # Die angeheftete Einbettung auf Discord (#622) zeigt ab jetzt die neue Woche.
        from services.discord_embeds import request_refresh
        request_refresh("achievement_week")
    except Exception as exc:
        _log_task_failure("achievement_of_week", exc)


async def _safe_achievement_recap():
    """Erfolge II (#622): montags 09:00 der Wochenrückblick per Mail - nur bei Aktivität, nur an die Person selbst."""
    try:
        from services.achievement_recap import queue_weekly_recaps
        res = await queue_weekly_recaps()
        logger.info(f"[scheduler] achievement_recap {res}")
    except Exception as exc:
        _log_task_failure("achievement_recap", exc)


async def _safe_feedback_requests():
    """Rückmeldung (#1196): am Tag nach Turnier oder Event einmal fragen - nur, wer dabei war."""
    try:
        from database import get_db
        from services.feedback import send_requests
        res = await send_requests(get_db())
        if res.get("sent"):
            logger.info(f"[scheduler] feedback_requests {res}")
    except Exception as exc:
        _log_task_failure("feedback_requests", exc)


async def _safe_helper_reminders():
    """Helferdienste (#1197): am Vortag erinnern - nur Bestätigte, je Dienst einmal."""
    try:
        from database import get_db
        from services.helper_calls import send_reminders
        res = await send_reminders(get_db())
        if res.get("sent"):
            logger.info(f"[scheduler] helper_reminders {res}")
    except Exception as exc:
        _log_task_failure("helper_reminders", exc)


async def _safe_duty_reminders_day():
    """Dienstplan (#2635, Stufe 2): am Vortag erinnern - je Person und Event eine Nachricht mit den Diensten des nächsten Tages."""
    try:
        from database import get_db
        from services.duty_reminders import send_day_before
        res = await send_day_before(get_db())
        if res.get("sent"):
            logger.info(f"[scheduler] duty_reminders_day {res}")
    except Exception as exc:
        _log_task_failure("duty_reminders_day", exc)


async def _safe_duty_reminders_soon():
    """Dienstplan (#2635, Stufe 2): kurz vor Beginn erinnern - je Dienst einmal, nicht wer direkt davor schon Dienst hat."""
    try:
        from database import get_db
        from services.duty_reminders import send_soon
        res = await send_soon(get_db())
        if res.get("sent"):
            logger.info(f"[scheduler] duty_reminders_soon {res}")
    except Exception as exc:
        _log_task_failure("duty_reminders_soon", exc)


async def _safe_event_day_before():
    """Events (#1676): am Vortag an alle Angemeldeten - Beginn, Packliste je Spiel, Anfahrt und Parken; je Anmeldung einmal."""
    try:
        from database import get_db
        from services.event_day_before import send_day_before
        res = await send_day_before(get_db())
        if res.get("sent"):
            logger.info(f"[scheduler] event_day_before {res}")
    except Exception as exc:
        _log_task_failure("event_day_before", exc)


async def _safe_year_review_notices():
    """Jahresrückblick (#1195): im Zeitraum einmal je Person und Jahr „Dein Jahr ist da“ - nur mit Aktivität."""
    try:
        from database import get_db
        from services.year_review import send_notices
        res = await send_notices(get_db())
        if res.get("sent"):
            logger.info(f"[scheduler] year_review_notices {res}")
    except Exception as exc:
        _log_task_failure("year_review_notices", exc)


async def _safe_prize_expiry():
    try:
        from services.prize_service import expire_overdue
        n = await expire_overdue()
        if n:
            logger.info(f"[scheduler] prize_expiry expired={n}")
    except Exception as exc:
        _log_task_failure("prize_expiry", exc)


async def _safe_review_account_expiry():
    """Prüfkonto für die App-Stores (#3146): nach 60 Tagen sperrt es sich von selbst."""
    try:
        from database import get_db
        from services.review_account import lock_expired
        if await lock_expired(get_db()):
            logger.info("[scheduler] review_account locked after expiry")
    except Exception as exc:
        _log_task_failure("review_account_expiry", exc)


async def _safe_f1_prize_reminders():
    try:
        from services.f1_prize_reminder import schedule_f1_prize_reminders
        res = await schedule_f1_prize_reminders()
        if res.get("notifications"):
            logger.info(f"[scheduler] f1_prize_reminders {res}")
    except Exception as exc:
        _log_task_failure("f1_prize_reminders", exc)


async def _safe_birthday_greetings():
    try:
        from services.birthday_mailer import queue_birthday_greetings
        res = await queue_birthday_greetings()
        if res.get("queued") or res.get("deduped"):
            logger.info("[scheduler] birthday_greetings completed")
    except Exception as exc:
        _log_task_failure("birthday_greetings", exc)


async def _safe_spam_digest():
    """Spamschutz (#2067): einmal am Tag „N Nachrichten im Spam-Ordner – bitte kurz prüfen“ - nur bei N > 0."""
    try:
        from database import get_db
        from services.spam_guard import queue_spam_digest
        res = await queue_spam_digest(get_db())
        if res.get("queued"):
            logger.info(f"[scheduler] spam_digest {res}")
    except Exception as exc:
        _log_task_failure("spam_digest", exc)


async def _safe_club_stats():
    """Statistik (#3090): Uptime Kuma und Search Console einmal am Tag als Tageswerte ablegen."""
    try:
        from database import get_db
        from services.club_stats_sources import collect
        res = await collect(get_db())
        logger.info(f"[scheduler] club_stats {res}")
    except Exception as exc:
        _log_task_failure("club_stats", exc)


async def _safe_club_birthday():
    """Vereinsgeburtstag (#644): ab 10:00 am Gründungstag einmal im Jahr der Gruß auf Discord (Ereignis eingeschaltet)."""
    try:
        from datetime import datetime
        from database import get_db
        from routes.seasons_routes import running_season
        from services import club_birthday, seasons
        db = get_db()
        res = await club_birthday.greet_on_discord(db, await running_season(db, club_birthday.SEASON), datetime.now(tz=seasons.VIENNA))
        if res.get("sent"):
            logger.info("[scheduler] club_birthday greeted on Discord")
    except Exception as exc:
        _log_task_failure("club_birthday", exc)


async def _safe_discord_announcements():
    try:
        from services.discord_announcements import announce_due
        res = await announce_due()
        if res.get("news") or res.get("events"):
            logger.info(f"[scheduler] discord_announcements {res}")
    except Exception as exc:
        _log_task_failure("discord_announcements", exc)


async def _safe_matchday_schedule():
    try:
        from database import get_db
        from services.matchday_schedule import persist_all_matchday_schedules
        res = await persist_all_matchday_schedules(get_db())
        if res.get("written"):
            logger.info(f"[scheduler] matchday_schedule {res}")
    except Exception as exc:
        _log_task_failure("matchday_schedule", exc)


async def _safe_dolibarr_products():
    try:
        from database import get_db
        from services import dolibarr_products
        res = await dolibarr_products.sync_all(get_db())
        if any(res.get(key) for key in ("created", "updated", "deactivated", "repaired", "errors")):
            logger.info(f"[scheduler] dolibarr_products {res}")
    except Exception as exc:
        _log_task_failure("dolibarr_products", exc)


async def _safe_billing_orders():
    try:
        # Erst fehlende Aufträge zu eingefrorenen Preisen nachholen (#1042), dann einsortieren.
        from database import get_db
        from services import billing_repair
        repaired = await billing_repair.repair_missing_orders(get_db())
        if repaired.get("repaired") or repaired.get("errors") or repaired.get("needs_review"):
            logger.info(f"[scheduler] billing_repair {repaired}")
    except Exception as exc:
        _log_task_failure("billing_repair", exc)
    try:
        from services.billing_orders import classify_due
        res = await classify_due()
        if res.get("looked"):
            logger.info(f"[scheduler] billing_orders {res}")
    except Exception as exc:
        _log_task_failure("billing_orders", exc)


async def _pull_discord_marks(db) -> None:
    """Vormerkungen anderer Prozesse (#1803, services/discord_marks.py) vor dem Lauf übernehmen."""
    from services import discord_bracket_state, discord_embed_queue, discord_marks

    try:
        await discord_marks.pull(db, lambda kind: discord_embed_queue._dirty.add(kind), discord_bracket_state.merge_remote)
    except Exception as exc:  # noqa: BLE001 - der volle Abgleich alle zehn Minuten holt es nach
        logger.warning("[scheduler] discord_marks: Abholen fehlgeschlagen type=%s", type(exc).__name__)


async def _safe_discord_embeds():
    """Live-Einbettungen (#569): geänderte Nachrichten bearbeiten - höchstens eine je Einbettung pro Minute."""
    try:
        from database import get_db
        from services.discord_bracket import sweep as sweep_brackets
        from services.discord_embeds import sweep
        await _pull_discord_marks(get_db())
        res = await sweep(get_db())
        if res.get("edited") or res.get("posted") or res.get("errors"):
            logger.info(f"[scheduler] discord_embeds {res}")
        brackets = await sweep_brackets(get_db())
        if brackets.get("edited") or brackets.get("posted") or brackets.get("errors"):
            logger.info(f"[scheduler] discord_brackets {brackets}")
    except Exception as exc:
        _log_task_failure("discord_embeds", exc)


async def _safe_discord_rank_ups():
    """Aufstiegs-Meldung (#2238): ist der erste vorgemerkte Aufstieg zehn Minuten alt, alle in einer Meldung senden."""
    try:
        from database import get_db
        from services.discord_rank_ups import flush_due
        res = await flush_due(get_db())
        if res.get("outcome"):
            logger.info(f"[scheduler] discord_rank_ups {res}")
    except Exception as exc:
        _log_task_failure("discord_rank_ups", exc)


async def _safe_discord_embeds_full():
    """Live-Einbettungen (#569): alle zehn Minuten jede Einbettung mit neuem „Stand“ schreiben."""
    try:
        from database import get_db
        from services.discord_bracket import sweep as sweep_brackets
        from services.discord_embeds import sweep
        res = await sweep(get_db(), full=True)
        if res.get("errors"):
            logger.info(f"[scheduler] discord_embeds_full {res}")
        brackets = await sweep_brackets(get_db(), full=True)
        if brackets.get("errors"):
            logger.info(f"[scheduler] discord_brackets_full {brackets}")
    except Exception as exc:
        _log_task_failure("discord_embeds_full", exc)


async def _safe_discord_scheduled_events():
    """Discord-Termine (#570): alle fünf Minuten Events und Turniere mit den Terminen im Server abgleichen."""
    try:
        from database import get_db
        from services.discord_scheduled import sync
        res = await sync(get_db())
        if res.get("created") or res.get("updated") or res.get("cancelled") or res.get("errors"):
            logger.info(f"[scheduler] discord_scheduled_events {res}")
    except Exception as exc:
        _log_task_failure("discord_scheduled_events", exc)


async def _safe_discord_widget():
    """Online-Zahl und Sprachkanäle für die Website (#581): jede Minute das Server-Widget holen."""
    try:
        from database import get_db
        from services.discord_widget import refresh
        await refresh(get_db())
    except Exception as exc:
        _log_task_failure("discord_widget", exc)


async def _safe_discord_bot_roles():
    """Discord-Rollen abgleichen (#302) - nur wenn der Bot verbunden ist."""
    try:
        from services.discord_bot import bot
        if bot.status().get("connected"):
            res = await bot.sync_roles()
            if res.get("changes"):
                logger.info(f"[scheduler] discord_bot_roles {res}")
    except Exception as exc:
        _log_task_failure("discord_bot_roles", exc)


async def _safe_discord_bot_watch():
    """Bot nach einem Abbruch neu starten (#302) - im Leader-Prozess, der Bot und Planer betreibt (#1803). Bleibt er
    trotz Einschalten unten, geht ein Alarm raus (#517)."""
    try:
        from database import get_db
        from services.discord_bot import bot
        if await bot.restart_if_down():
            logger.info("[scheduler] discord_bot_watch: Bot neu gestartet")
        status = bot.status()
        settings = await get_db().settings.find_one({"id": "discord"}, {"_id": 0, "bot_enabled": 1, "bot_token": 1}) or {}
        if settings.get("bot_enabled") and settings.get("bot_token") and not status.get("running"):
            from services.ops_alerts import notify
            await notify(get_db(), "discord_bot_offline", "Discord-Bot offline",
                         status.get("last_error") or "Der Bot läuft nicht, obwohl er eingeschaltet ist.", key="discord:bot")
    except Exception as exc:
        _log_task_failure("discord_bot_watch", exc)


async def _safe_discord_voice_xp():
    """Eine Minute Sprachkanal für verknüpfte Konten (#2237) - im Leader-Prozess, wo der Bot läuft."""
    try:
        from database import get_db
        from services import discord_xp
        from services.discord_bot import bot
        await discord_xp.voice_tick(get_db(), bot.live_client())
    except Exception as exc:
        _log_task_failure("discord_voice_xp", exc)


async def _safe_dolibarr_public():
    """Vereinsdaten und Vorstand (#326) sowie Sponsoren und Partner (#405) aus Dolibarr: stündlich
    nachlesen, alter Stand bleibt bei Fehlern."""
    try:
        from services.club_facts import refresh_due
        res = await refresh_due()
        if res.get("ok"):
            logger.info(f"[scheduler] dolibarr_public {res}")
    except Exception as exc:
        _log_task_failure("dolibarr_public", exc)
    try:
        # Mitgliedsbeiträge für „Mitglied werden“ (#1251): derselbe Stand wie im Antrag, stündlich nachgelesen.
        from services.membership_fees import refresh_due as refresh_fees
        res = await refresh_fees()
        if res.get("ok"):
            logger.info(f"[scheduler] membership_fees {res}")
    except Exception as exc:
        _log_task_failure("membership_fees", exc)
    try:
        from services.dolibarr_sponsors import refresh_due as refresh_sponsors
        res = await refresh_sponsors()
        if res.get("ok"):
            logger.info(f"[scheduler] dolibarr_sponsors {res}")
    except Exception as exc:
        _log_task_failure("dolibarr_sponsors", exc)
    try:
        # Ehrungen auf öffentlichen Profilen (#848): nur für Konten mit Schalter; was der Verein zurückzieht, geht raus.
        from services.dolibarr_honours import refresh_due as refresh_honours
        res = await refresh_honours()
        if res.get("refreshed"):
            logger.info(f"[scheduler] dolibarr_honours {res}")
    except Exception as exc:
        _log_task_failure("dolibarr_honours", exc)
    try:
        # Helferdienste für die Erfolge (#615): die Teilnahmen je Mitglied höchstens einmal am Tag, wenige je Lauf.
        from services.member_activity import refresh_due as refresh_helper_counts
        res = await refresh_helper_counts()
        if res.get("refreshed") or res.get("error"):
            logger.info(f"[scheduler] helper_counts {res}")
    except Exception as exc:
        _log_task_failure("helper_counts", exc)


async def _safe_billing_reconcile():
    """Täglicher Abgleich (#321): jeden Beleg neu lesen, auch bezahlte."""
    try:
        from services.billing_orders import reconcile_due
        res = await reconcile_due()
        if res.get("looked"):
            logger.info(f"[scheduler] billing_reconcile {res}")
    except Exception as exc:
        _log_task_failure("billing_reconcile", exc)


async def _safe_billing_sync():
    try:
        from services.billing_orders import sync_due
        res = await sync_due()
        if res.get("changed"):
            logger.info(f"[scheduler] billing_sync {res}")
    except Exception as exc:
        _log_task_failure("billing_sync", exc)


async def _safe_member_announcements():
    # Zwei eigene Versuche (#2553): ein Fehler bei den Mitglieder-News lässt den App-Push in diesem Takt nicht ausfallen.
    try:
        from services.member_announcements import notify_due
        res = await notify_due()
        if res.get("items"):
            logger.info(f"[scheduler] member_announcements {res}")
    except Exception as exc:
        _log_task_failure("member_announcements", exc)
    try:
        # Öffentliche News „nur App“ (#1532): App-Push an alle mit Zustimmung - einmal je Beitrag und Person.
        from database import get_db
        from services.member_announcements import notify_app_news
        app_news = await notify_app_news(get_db())
        if app_news.get("items"):
            logger.info(f"[scheduler] member_announcements app_news {app_news}")
    except Exception as exc:
        _log_task_failure("member_announcements_app_news", exc)


async def _safe_event_photo_notices():
    try:
        from services.event_photos import notify_due
        res = await notify_due()
        if res.get("items"):
            logger.info(f"[scheduler] event_photo_notices {res}")
    except Exception as exc:
        _log_task_failure("event_photo_notices", exc)


async def _safe_achievement_queue():
    try:
        from services.achievement_queue import flush_awards, process_queue
        await process_queue()
        await flush_awards()
    except Exception as exc:
        _log_task_failure("achievement_queue", exc)


async def _safe_achievement_sweep():
    try:
        from services.achievement_queue import scheduled_sweep
        await scheduled_sweep()
    except Exception as exc:
        _log_task_failure("achievement_sweep", exc)


async def _safe_awards_backfill():
    """Auszeichnungen (#230): alte Turniere einmalig nachtragen, solange noch keine da sind."""
    try:
        from database import get_db
        from services.awards import backfill_awards
        await backfill_awards(get_db())
    except Exception as exc:
        _log_task_failure("awards_backfill", exc)


async def _safe_dolibarr_sync():
    try:
        from database import get_db
        from services.dolibarr_sync import report_outcome, run_sync
        res = await run_sync()
        # Alarm (#517, entprellt #3123): Netzfehler erst nach mehreren Läufen in Folge, Einstellungsfehler sofort;
        # je Ausfall eine Meldung, bei der Rückkehr die Entwarnung.
        await report_outcome(get_db(), res)
    except Exception as exc:
        _log_task_failure("dolibarr_sync", exc)
    try:
        # Beitrittsanträge (#328): hängende Sendungen wieder versuchen, offene Anträge nachlesen,
        # liegengebliebene Entscheidungsmails einreihen (#1444).
        from services.dolibarr_applications import refresh_due as refresh_applications
        res = await refresh_applications()
        if res.get("ok") and (res.get("sent") or res.get("checked") or res.get("notified")):
            logger.info(f"[scheduler] dolibarr_applications {res}")
    except Exception as exc:
        _log_task_failure("dolibarr_applications", exc)


async def _safe_dolibarr_pending():
    try:
        from services.dolibarr_sync import process_pending
        await process_pending()
        # Offene Anträge nach einem signierten Webhook (#1540) - dieselbe Warteschlange, eigener Verarbeiter.
        from services.vereine_webhooks import process_pending_applications
        await process_pending_applications()
    except Exception as exc:
        _log_task_failure("dolibarr_pending", exc)


async def _safe_dolibarr_participations():
    """Teilnahmen in die Mitgliederakte (#847): Check-ins und Turnierenden melden, Widerrufenes zurücknehmen."""
    try:
        from services.dolibarr_participations import run_due
        res = await run_due()
        if any(res.get(key) for key in ("sent", "replaced", "retracted", "failed", "error")):
            logger.info(f"[scheduler] dolibarr_participations {res}")
    except Exception as exc:
        _log_task_failure("dolibarr_participations", exc)


async def _safe_jersey_numbers():
    """Wunschnummer (#2034): nachtragen, was noch nicht in Dolibarr steht (Feld fehlt, nicht erreichbar, keine Zuordnung)."""
    try:
        from services.jersey_numbers import sync_pending
        res = await sync_pending()
        if any(state not in ("ok", "skipped") for state in res):
            logger.info(f"[scheduler] jersey_numbers {res}")
    except Exception as exc:
        _log_task_failure("jersey_numbers", exc)


async def _safe_dolibarr_ballot_watch():
    """Abstimmung live (#844): alle fünf Sekunden nachsehen, ob es Zeit ist - während einer Versammlung alle fünf Sekunden
    in den Feed, sonst jede Minute."""
    try:
        from services.dolibarr_ballot_watch import run_due
        res = await run_due()
        if res.get("opened") or res.get("error"):
            logger.info(f"[scheduler] dolibarr_ballot_watch {res}")
    except Exception as exc:
        _log_task_failure("dolibarr_ballot_watch", exc)


async def _safe_youtube_feed():
    """Neue YouTube-Videos als News (#578) - alle 15 Minuten, ein Replikat; aus = kein Abruf."""
    try:
        from database import get_db
        from services.youtube_feed import sync
        res = await sync(get_db())
        if res.get("created") or res.get("error"):
            logger.info(f"[scheduler] youtube_feed {res}")
    except Exception as exc:
        _log_task_failure("youtube_feed", exc)


async def _safe_github_releases():
    """App-Releases von GitHub holen (#309) - alle zehn Minuten, ein Replikat."""
    try:
        from database import get_db
        from services.github_releases import sync
        await sync(get_db())
    except Exception as exc:
        _log_task_failure("github_releases", exc)


async def _safe_steam_presence():
    """„Gerade in Steam“ (#584): alle zwei Minuten die Konten mit Opt-in bei Steam abfragen - kein Verlauf."""
    try:
        from database import get_db
        from services.steam_presence import poll
        res = await poll(get_db())
        if res.get("error") and res["error"] != "no_api_key":
            logger.info(f"[scheduler] steam_presence {res}")
    except Exception as exc:
        _log_task_failure("steam_presence", exc)


async def _safe_twitch_clips():
    """Clips des Vereinskanals (#579): stündlich die Top-Clips der letzten 30 Tage - aus = kein Abruf."""
    try:
        from database import get_db
        from services.twitch_clips import fetch_clips
        res = await fetch_clips(get_db())
        if res.get("error"):
            logger.info(f"[scheduler] twitch_clips {res}")
    except Exception as exc:
        _log_task_failure("twitch_clips", exc)


async def _safe_twitch_poll():
    try:
        from services.twitch_service import twitch_poll_loop
        await twitch_poll_loop()
    except Exception as exc:
        _log_task_failure("twitch_poll", exc)


async def _safe_game_server_sync():
    try:
        from routes.game_server_routes import sync_configured_game_servers
        res = await sync_configured_game_servers()
        if res.get("processed"):
            logger.info(f"[scheduler] game_server_sync processed={res.get('processed')} failed={res.get('failed')}")
    except Exception as exc:
        _log_task_failure("game_server_sync", exc)


async def _safe_mobile_push_receipts():
    try:
        from services.push_notifications import check_recent_mobile_push_receipts
        res = await check_recent_mobile_push_receipts(limit=100)
        if res.get("checked") or res.get("errors") or res.get("disabled"):
            logger.info(f"[scheduler] mobile_push_receipts {res}")
    except Exception as exc:
        _log_task_failure("mobile_push_receipts", exc)


async def _safe_chat_attachment_cleanup():
    try:
        from services.chat_attachments import purge_stale_attachments
        removed = await purge_stale_attachments()
        if removed:
            logger.info(f"[scheduler] chat_attachment_cleanup removed={removed}")
    except Exception as exc:
        _log_task_failure("chat_attachment_cleanup", exc)


async def _safe_erasure_file_cleanup():
    """Kontolöschung (#1039): Dateien, deren Löschung beim ersten Mal scheiterte, erneut versuchen."""
    try:
        from database import get_db
        from services.account_erasure import retry_file_cleanups
        removed = await retry_file_cleanups(get_db())
        if removed:
            logger.info(f"[scheduler] erasure_file_cleanup removed={removed}")
    except Exception as exc:
        _log_task_failure("erasure_file_cleanup", exc)


async def _safe_result_holds():
    """Ergebnisse mit „Rückgängig“ (#1156): veröffentlicht, was der Zeitgeber im Server verpasst hat (Neustart)."""
    try:
        from database import get_db
        from services.result_hold import publish_due_holds
        published = await publish_due_holds(get_db())
        if published:
            logger.info(f"[scheduler] result_holds published={published}")
    except Exception as exc:
        _log_task_failure("result_holds", exc)


async def _safe_match_deadlines():
    """Fristen im Spiel (#1551): Vorschlag „nicht erschienen“ an die Turnierleitung und „Ergebnis gilt“ nach Frist."""
    try:
        from database import get_db
        from services.match_deadline_sweep import sweep
        result = await sweep(get_db())
        if result.get("proposed") or result.get("confirmed"):
            logger.info(f"[scheduler] match_deadlines proposed={result['proposed']} confirmed={result['confirmed']}")
    except Exception as exc:
        _log_task_failure("match_deadlines", exc)


async def _safe_league_veto():
    """Veto der Liga (#1618, D.3): abgelaufene Fristen auflösen - alle 10 Sekunden, nur laufende Vetos mit erreichter Frist. Danach
    die Erinnerung „Map-Veto wartet“ (D.4, #1651) an Seiten, die am Zug sind und das Veto nicht offen haben."""
    try:
        from database import get_db
        from services.league_veto_sweep import nudge, sweep
        result = await sweep(get_db())
        if result.get("auto"):
            logger.info(f"[scheduler] league_veto auto={result['auto']}")
        nudged = await nudge(get_db())
        if nudged:
            logger.info(f"[scheduler] league_veto nudged={nudged}")
    except Exception as exc:
        _log_task_failure("league_veto", exc)


async def _safe_draw_show():
    """Show-Auslosung (#1590): Erinnerung an die Turnierleitung, nach der Frist lost der Server selbst."""
    try:
        from database import get_db
        from services.draw_show import sweep
        result = await sweep(get_db())
        if result.get("reminded") or result.get("drawn"):
            logger.info(f"[scheduler] draw_show reminded={result['reminded']} drawn={result['drawn']}")
    except Exception as exc:
        _log_task_failure("draw_show", exc)


async def _safe_league_discord():
    """Liga im Discord (#1642): Spieltag-Zusammenfassung und Saisonende-Meldung, je Season eingeschaltet - jede genau einmal."""
    try:
        from database import get_db
        from services.league_discord import sweep
        result = await sweep(get_db())
        if result.get("matchday") or result.get("season_end"):
            logger.info(f"[scheduler] league_discord matchday={result['matchday']} season_end={result['season_end']}")
    except Exception as exc:
        _log_task_failure("league_discord", exc)


async def _safe_match_rooms():
    """Matchräume im Discord (#1672): je Liga- oder Online-Spiel anlegen, nach dem Ergebnis archivieren, nach der Frist löschen."""
    try:
        from database import get_db
        from services.match_rooms import sweep
        result = await sweep(get_db())
        if any(result.values()):
            logger.info(f"[scheduler] match_rooms opened={result['opened']} joined={result['joined']} archived={result['archived']} deleted={result['deleted']}")
    except Exception as exc:
        _log_task_failure("match_rooms", exc)


async def _safe_league_start_rights():
    """Startrechte der Liga (#1627, F.2a): Fristen für die Zusage, Nachrücken, Erinnerung - nur für Seasons mit der Einstellung."""
    try:
        from database import get_db
        from services.league_start_rights import sweep
        result = await sweep(get_db())
        if any(result.values()):
            logger.info(f"[scheduler] league_start_rights expired={result['expired']} filled={result['filled']} "
                        f"restored={result['restored']} reminded={result['reminded']} announced={result['announced']}")
    except Exception as exc:
        _log_task_failure("league_start_rights", exc)


async def _safe_league_season_shortfall():
    """Zu wenige für den Spielplan (#2607, Nr. 302): Ist die Anmeldung zu, hört die Leitung es einmal je Season - nie automatisch abgesagt."""
    try:
        from database import get_db
        from services.league_season_cancel import shortfall_sweep
        result = await shortfall_sweep(get_db())
        if result.get("told"):
            logger.info(f"[scheduler] league_season_shortfall told={result['told']}")
    except Exception as exc:
        _log_task_failure("league_season_shortfall", exc)


async def _safe_event_tally_stock():
    """Bestand der Getränke-Strichliste (#2655): vorgemerkte Lagerbewegungen nach Dolibarr bringen - je Strich genau einmal
    (Übernahme mit Frist, vor erneutem Senden nachsehen) - und den Lagerstand offener Listen nachlesen, sobald er älter als
    eine Minute ist: ab 24 h vor Beginn bis zum Ende des Zeitfensters."""
    try:
        from database import get_db
        from services.event_tally import stock_job
        result = await stock_job(get_db())
        if result.get("done") or result.get("failed"):
            logger.info(f"[scheduler] event_tally_stock done={result.get('done')} failed={result.get('failed')} waiting={result.get('waiting')}")
    except Exception as exc:
        _log_task_failure("event_tally_stock", exc)


async def _safe_event_poll_freeze():
    """Abstimmungen am Event (#2627): abgelaufene kurz nach der Frist einfrieren - nicht erst beim ersten Lesen. Genau
    einmal je Abstimmung (bedingtes Schreiben unter ihrer Sperre)."""
    try:
        from database import get_db
        from services.event_polls import freeze_sweep
        result = await freeze_sweep(get_db())
        if result.get("frozen"):
            logger.info(f"[scheduler] event_poll_freeze frozen={result['frozen']}")
        # Standorte (#2636): Hat eine Abstimmung dabei Zeit oder Ort geändert, geht die Nachricht an die Teilnehmer hinaus.
        from services.event_site_actions import deliver_pending
        sent = await deliver_pending(get_db())
        if sent:
            logger.info(f"[scheduler] event_site_notices sent={sent}")
    except Exception as exc:
        _log_task_failure("event_poll_freeze", exc)


async def _safe_event_poll_reminders():
    """Abstimmungen am Event (#2618): vor der Frist an alle, die abstimmen dürfen und noch nicht abgestimmt haben - je
    Person und Abstimmung genau einmal (``dedupe_key``)."""
    try:
        from database import get_db
        from services.event_polls import reminder_sweep
        result = await reminder_sweep(get_db())
        if result.get("notified"):
            logger.info(f"[scheduler] event_poll_reminders polls={result['polls']} notified={result['notified']}")
    except Exception as exc:
        _log_task_failure("event_poll_reminders", exc)


async def _safe_event_minimum_shortfall():
    """Mindestanzahl bis zu einer Frist (#2614): Frist vorbei und zu wenige - die Turnierleitung hört es einmal je Event und Frist,
    mit dem Vorschlag abzusagen. Nie automatisch abgesagt."""
    try:
        from database import get_db
        from services.event_minimum import shortfall_sweep
        result = await shortfall_sweep(get_db())
        if result.get("told"):
            logger.info(f"[scheduler] event_minimum_shortfall told={result['told']}")
    except Exception as exc:
        _log_task_failure("event_minimum_shortfall", exc)


async def _safe_league_moments():
    """Saisonende-Moment (#1639): ein ausgelassener Abgleich (Sperre belegt, Abbruch) holt hier nach - Marke an der Season."""
    try:
        from database import get_db
        from services.league_moments import sweep
        result = await sweep(get_db())
        if result.get("synced"):
            logger.info(f"[scheduler] league_moments synced={result['synced']}")
    except Exception as exc:
        _log_task_failure("league_moments", exc)


async def _safe_proof_photo_retention():
    """Nachweise zu Spielen (#1157, #2360): nie verwendete nach 24 Stunden; Turniere 30 Tage nach dem Hochladen, Liga-Staffeln
    nach Season-Ende plus Frist, MOSS nach Verfahrensende plus Einspruchsfrist (``match_proof_retention.purge``)."""
    try:
        from database import get_db
        from services.match_proof_retention import purge, rescan_stuck
        removed = await purge(get_db())
        if removed:
            logger.info(f"[scheduler] proof_photo_retention removed={removed}")
        # Bilder, deren Bildprüfung sich beim Hochladen nicht anstoßen ließ (#2360): neu einreihen.
        requeued = await rescan_stuck(get_db())
        if requeued:
            logger.info(f"[scheduler] proof_photo_retention rescan={requeued}")
    except Exception as exc:
        _log_task_failure("proof_photo_retention", exc)


async def _safe_match_attention():
    """„Braucht Aufmerksamkeit“ (#1160): je neuem „Ergebnis fehlt“ oder „Station defekt“ eine Nachricht."""
    try:
        from database import get_db
        from services.match_attention import sweep
        sent = await sweep(get_db())
        if sent:
            logger.info(f"[scheduler] match_attention sent={sent}")
    except Exception as exc:
        _log_task_failure("match_attention", exc)


async def _safe_quiet_digest():
    """Ruhezeit (#1206): nach dem Ende zurückgehaltene Meldungen freigeben, je Person eine Sammelmeldung."""
    try:
        from database import get_db
        from services.quiet_hours import release_due
        done = await release_due(get_db())
        if done.get("released"):
            logger.info(f"[scheduler] quiet_digest released={done['released']} digests={done['digests']}")
    except Exception as exc:
        _log_task_failure("quiet_digest", exc)


async def _safe_mail_digest():
    """Sammel-Mail (#1662): fällige Sammel-Mails einreihen - je Person und Zeitraum genau eine."""
    try:
        from database import get_db
        from services.mail_digest import send_due
        done = await send_due(get_db())
        if done.get("digests"):
            logger.info(f"[scheduler] mail_digest digests={done['digests']} items={done['items']}")
    except Exception as exc:
        _log_task_failure("mail_digest", exc)


async def _safe_media_scan():
    try:
        from services.media_scan import process_pending
        result = await process_pending(limit=10)
        if result.get("processed"):
            logger.info(f"[scheduler] media_scan processed={result['processed']}")
    except Exception as exc:
        _log_task_failure("media_scan", exc)


async def _safe_ops_retention():
    """Versandlogs und Adminaktionen nach der Frist unter Betrieb → Alarme löschen (#517)."""
    try:
        from database import get_db
        from services.ops_alerts import purge_old_logs
        removed = await purge_old_logs(get_db())
        if any(removed.values()):
            logger.info(f"[scheduler] ops_retention removed={removed}")
        # Nachweise gelöschter Konten (#1029): drei Jahre nach der Löschung endgültig weg.
        from services.account_erasure import purge_expired_records
        expired = await purge_expired_records(get_db())
        if expired:
            logger.info(f"[scheduler] erased_account_records removed={expired}")
        # Aufgelöste Teams (#2128, TM8): nach der Frist bleiben nur Name und Kürzel für alte Turniere.
        from services.team_dissolve import purge_dissolved_teams
        purged_teams = await purge_dissolved_teams(get_db())
        if purged_teams:
            logger.info(f"[scheduler] dissolved_teams purged={purged_teams}")
        # Geschlossene Ticket-Räume im Discord (#2252): nach der Frist (Vorgabe 30 Tage) gelöscht.
        try:
            from services.tickets import purge_due as purge_ticket_rooms
            rooms = await purge_ticket_rooms(get_db())
            if rooms:
                logger.info(f"[scheduler] ticket_rooms deleted={rooms}")
        except Exception as exc:  # noqa: BLE001 - die übrigen Fristen laufen trotzdem
            logger.warning(f"[scheduler] ticket_rooms: {type(exc).__name__}")
        # Statistik je Server (#631): wer wann aktiv war, bleibt nur für die 30-Tage-Zahl.
        from services.discord_stats import purge_old as purge_discord_activity
        gone = await purge_discord_activity(get_db())
        if gone:
            logger.info(f"[scheduler] discord_activity_servers removed={gone}")
        # Namen von Fast-Lap-Gästen ohne Konto (#1585): nach 90 Tagen nur noch „Gast <Nummer>“.
        from services.fastlap_guests import expire_guest_names
        renamed = await expire_guest_names(get_db())
        if renamed:
            logger.info(f"[scheduler] fastlap_guest_names expired={renamed}")
        # App-Sitzungen ohne Aktivität seit 30 Tagen (#942) schließen - sie stünden sonst 90 Tage in der Liste.
        from services.auth_sessions import purge_stale_app_sessions
        closed = await purge_stale_app_sessions(get_db())
        if closed:
            logger.info(f"[scheduler] stale_app_sessions closed={closed}")
        # Gamertag-Druckdateien gelöschter Konten (#1711): weg, sobald kein offener Printful-Auftrag sie braucht.
        from services.shop_gamertag import complete_pending_erasures
        finished = await complete_pending_erasures(get_db())
        if finished:
            logger.info(f"[scheduler] gamertag_files erased={finished}")
        # Druckdateien mit Gamertag (#2069): ebenso.
        from services.shop_print_files import complete_pending_erasures as complete_print_file_erasures
        finished = await complete_print_file_erasures(get_db())
        if finished:
            logger.info(f"[scheduler] print_files erased={finished}")
        # Druckdateien mit Name oder Nummer 90 Tage nach Abschluss der Bestellung (#1731).
        from services.shop_retention import purge_order_files
        purged = await purge_order_files(get_db())
        if purged["orders"]:
            logger.info(f"[scheduler] shop_order_files purged={purged}")
        # Mockups (#1710): alte Aufträge, ersetzte Bilder und liegengebliebene Beispieldateien.
        from services.shop_mockups import purge as purge_mockups
        await purge_mockups(get_db())
        # Gamertag-Mockups der Kasse (#1710): ohne Bestellung nach 2 Tagen, bestellte mit den Druckdateien.
        from services.shop_buyer_mockups import purge as purge_buyer_mockups
        await purge_buyer_mockups(get_db())
    except Exception as exc:
        _log_task_failure("ops_retention", exc)
    # Reserveabgleich mit Printful (#1720) in eigenem try: Nach einer Wiederherstellung hebt er die Sperre auf (#1730) -
    # ein Fehler beim Aufräumen davor darf ihn nicht verhindern.
    try:
        from database import get_db
        # Verpasste Webhooks nachholen - nur mit lesbarem Schlüssel.
        from services import printful_client, shop_config
        from services.shop_printful_webhooks import reconcile as reconcile_printful
        printful_key = await shop_config.printful_api_key(get_db())
        if printful_key:
            # Nach einer Wiederherstellung (#1730) der vollständige Abgleich - ohne Fehler hebt er die Sperre auf.
            from services import shop_operations, shop_restore
            provider = printful_client.PrintfulClient(printful_key)
            if await shop_operations.restore_pending(get_db()):
                reconciled = await shop_restore.after_restore(get_db(), provider)
            else:
                reconciled = await reconcile_printful(get_db(), provider)
            if reconciled["changed"] or reconciled["failed"] or reconciled.get("released"):
                logger.info(f"[scheduler] printful_reconcile {reconciled}")
    except Exception as exc:
        _log_task_failure("ops_retention_printful", exc)
    # Dienstplan (#2635, Stufe 2): Begründungen und Antworten zu Änderungswünschen 30 Tage nach dem Ende des Blocks - eine Frist aus
    # DATA_PROTECTION.md, darum unabhängig von den Schritten oben (Review #2635).
    try:
        from database import get_db
        from services.duty_requests import purge_reasons
        cleared = await purge_reasons(get_db())
        if cleared:
            logger.info(f"[scheduler] duty_request_reasons cleared={cleared}")
    except Exception as exc:
        _log_task_failure("ops_retention_duty_reasons", exc)
    # Geänderte Benutzernamen (#2700): der alte Name nach 90 Tagen weg vom Konto - eigene Frist, eigener Schritt.
    try:
        from database import get_db
        from services.usernames import purge_username_history
        released = await purge_username_history(get_db())
        if released:
            logger.info(f"[scheduler] username_history released={released}")
    except Exception as exc:
        _log_task_failure("ops_retention_username_history", exc)
    # Schicht-Wünsche (#2718): Wunsch und Notiz 30 Tage nach dem Tag - eigene Frist, eigener Schritt.
    try:
        from database import get_db
        from services.duty_shift_wishes import purge as purge_shift_wishes
        removed = await purge_shift_wishes(get_db())
        if removed:
            logger.info(f"[scheduler] duty_shift_wishes removed={removed}")
    except Exception as exc:
        _log_task_failure("ops_retention_duty_shift_wishes", exc)


async def _safe_media_scan_purge():
    try:
        from database import get_db
        from services.media_scan import purge_quarantine
        removed = await purge_quarantine(get_db())
        if removed:
            logger.info(f"[scheduler] media_scan_purge removed={removed}")
    except Exception as exc:
        _log_task_failure("media_scan_purge", exc)


async def _safe_ops_checks():
    """Auto-Checks für den Betrieb (#265): Ampel speichern, rote Checks melden."""
    try:
        from database import get_db
        from services.ops_alerts import alert_red_checks
        from services.ops_checks import run_checks

        db = get_db()
        run = await run_checks(db)
        sent = await alert_red_checks(db, run)
        if run.get("status") != "ok" or sent:
            logger.info(f"[scheduler] ops_checks status={run.get('status')} failing={run.get('failing')} alerts={len(sent)}")
    except Exception as exc:
        _log_task_failure("ops_checks", exc)


async def _safe_ops_reachability():
    """Erreichbarkeit (#1657): Website, API und Datenbank jede Minute - Ausfall und Wiederkehr melden, Statusseite."""
    try:
        from database import get_db
        from services.ops_reachability import run_reachability

        state = await run_reachability(get_db())
        if state.get("overall") != "ok":
            from services.log_safe import log_safe

            down = [key for key, row in (state.get("targets") or {}).items() if row.get("state") == "down"]
            logger.info("[scheduler] ops_reachability down=%s", log_safe(",".join(down)))
    except Exception as exc:
        _log_task_failure("ops_reachability", exc)


async def _ops_reachability_job():
    """Wie ``_single_replica``, aber: Lässt sich die Sperre nicht holen, weil die Datenbank nicht antwortet, prüft der Lauf
    trotzdem - genau dann muss jemand den Ausfall bemerken (der Stand bleibt im Speicher, die Meldung kommt mit der
    Wiederkehr). Eine Sperre, die ein anderes Replikat hält, heißt weiter: aussetzen."""
    from database import get_db
    from services import maintenance
    from services.mutation_lock import MutationLockBusy, MutationLockLost, mutation_lock

    try:
        # Schreibpause fürs Backup (#1009): den Takt auslassen wie die anderen Intervall-Jobs.
        if await maintenance.active_state(get_db()):
            return
    except Exception:  # noqa: BLE001 - ohne Datenbank gibt es auch keine Schreibpause
        pass
    ran = False
    try:
        async with mutation_lock(get_db(), scheduler_lock_resource("ops_reachability"), wait_seconds=0.0, lease_seconds=90.0):
            ran = True
            await _safe_ops_reachability()
        return
    except (MutationLockBusy, MutationLockLost):
        return
    except Exception:  # noqa: BLE001 - Sperre nicht holbar: meist ist die Datenbank weg
        logger.debug("[scheduler] ops_reachability runs without lease")
    if not ran:
        await _safe_ops_reachability()


async def _safe_ops_daily_summary():
    """Tageszusammenfassung (#1657): alle 15 Minuten nachsehen, ob die Stunde erreicht und heute noch nichts raus ist."""
    try:
        from database import get_db
        from services.ops_digest import send_daily_summary

        outcome = await send_daily_summary(get_db())
        if outcome.get("sent"):
            logger.info("[scheduler] ops_daily_summary sent")
    except Exception as exc:
        _log_task_failure("ops_daily_summary", exc)


def _parse_dt(value):
    """Ein gespeicherter Zeitpunkt in UTC - ohne Zone gilt die Wiener Uhr (#1568, ``date_text.as_utc``)."""
    return as_utc(value)


def _next_status(doc: dict, now: datetime, kind: str = "tournament") -> str | None:
    status = doc.get("status")
    if kind == "event":
        reg_enabled = bool(doc.get("has_registration") or doc.get("registration_url"))
        reg_from = _parse_dt(doc.get("registration_opens_at"))
        reg_until = _parse_dt(doc.get("registration_closes_at"))
    else:
        reg_from = _parse_dt(doc.get("registration_open_from"))
        reg_until = _parse_dt(doc.get("registration_open_until"))
        if kind == "f1":
            reg_enabled = doc.get("online_registration_enabled") is True and doc.get("registration_enabled") is True and bool(reg_from or reg_until)
        else:
            reg_enabled = doc.get("registration_enabled") is not False and not doc.get("is_invite_only")
    check_from = _parse_dt(doc.get("check_in_from"))
    check_until = _parse_dt(doc.get("check_in_until"))
    start = _parse_dt(doc.get("start_date"))
    end = _parse_dt(doc.get("end_date"))

    if status in ("draft", "paused", "completed", "results_published", "archived", "cancelled"):
        return None
    auto_start_enabled = bool(doc.get("auto_start_enabled"))
    if end and now >= end and kind == "f1":
        # Eine Fast Lap beendet die Turnierleitung (#1584): erst „Beendet“ oder „Ergebnisse veröffentlicht“ von Hand
        # legt Gewinne und Saisonpunkte an. Öffentlich zeigt sie nach dem Ende trotzdem „Beendet“ (public_phase).
        return None
    if end and now >= end and (kind != "tournament" or auto_start_enabled):
        return "completed"
    if status == "scheduled" and reg_enabled and reg_from and now >= reg_from and (not reg_until or now <= reg_until):
        return "registration_open"
    if kind != "event" and status in ("scheduled", "registration_open", "registration_closed") and check_from and now >= check_from and (not check_until or now <= check_until):
        return "check_in"
    if status == "registration_open" and reg_until and now > reg_until:
        return "registration_closed"
    # Turniere bleiben nach dem Check-in-Ende im Check-in (#1551): das Ende baut den Baum (_close_due_checkins).
    if status == "check_in" and check_until and now > check_until and kind != "tournament":
        return "registration_closed"
    if status in ("scheduled", "registration_open", "registration_closed", "check_in", "checkin_open") and start and now >= start:
        if kind == "tournament" and not auto_start_enabled:
            return None
        return "live"
    return None


async def _prepare_tournament_transition(db, doc: dict, next_status: str) -> bool:
    # Das Öffnen des Check-ins legt nichts fest (#1551) - der Baum entsteht mit dessen Ende oder beim Start.
    if next_status != "live":
        return True
    try:
        from routes.tournament_common import _collect_plan_matches, _planning_report
        from routes.tournament_lifecycle_routes import (
            _finalize_bracket_for_checkin,
            _live_start_blocker,
            close_check_in,
        )
        tournament = {**doc, "status": next_status}
        if doc.get("status") == "check_in":
            await close_check_in(db, tournament, None)
            # Das frühere Check-in-Ende (#1938) steht jetzt am Turnier - der Statuswechsel prüft gegen diesen Stand.
            doc["check_in_until"] = tournament.get("check_in_until")
        else:
            await _finalize_bracket_for_checkin(db, tournament, None)
        if next_status == "live":
            matches, current = await _collect_plan_matches(db, doc["id"])
            participant_count = await db.tournament_registrations.count_documents({
                "tournament_id": doc["id"],
                "status": {"$in": ["approved", "checked_in"]},
            })
            report = _planning_report(
                matches,
                current,
                participant_count=participant_count,
                require_fixed_bracket=True,
            )
            if _live_start_blocker(report, force=False):
                logger.warning(
                    "[scheduler] tournament auto-start blocked for %s errors=%s",
                    doc.get("id"),
                    report.get("error_count", 0),
                )
                return False
        return True
    except Exception as exc:
        logger.warning(
            "[scheduler] tournament transition preparation failed for %s type=%s",
            doc.get("id"),
            type(exc).__name__,
        )
        return next_status == "check_in"


async def _discord_status_changed(db, doc: dict, status: str) -> None:
    """Zeitgesteuerte Wechsel melden sich im Discord wie die von Hand (#572) - vorher blieben sie stumm."""
    try:
        from services.discord_threads import status_changed
        await status_changed(db, doc, doc.get("status"), status)
    except Exception as exc:  # noqa: BLE001
        logger.warning("[scheduler] discord status %s: %s", doc.get("id"), type(exc).__name__)


# Felder, auf denen die Entscheidung von _next_status beruht. Geschrieben wird nur, wenn sie seit dem Lesen
# unverändert sind (#1041) - eine Pause, ein Abbruch oder ein verschobener Start von Hand gewinnt immer.
_TRANSITION_FIELDS = {
    "tournament": ("status", "start_date", "end_date", "auto_start_enabled", "registration_enabled", "is_invite_only",
                   "registration_open_from", "registration_open_until", "check_in_from", "check_in_until"),
    "f1": ("status", "start_date", "end_date", "online_registration_enabled", "registration_enabled",
           "registration_open_from", "registration_open_until", "check_in_from", "check_in_until"),
    "event": ("status", "start_date", "end_date", "has_registration", "registration_url",
              "registration_opens_at", "registration_closes_at"),
}
STATUS_LOCK_WAIT_SECONDS = 1.0


def _transition_guard(doc: dict, kind: str) -> dict:
    """Filter für den Statuswechsel: derselbe Datensatz im selben Zustand, in dem er gelesen wurde."""
    guard = {"id": doc["id"]}
    for field in _TRANSITION_FIELDS[kind]:
        guard[field] = doc.get(field)
    return guard


async def _write_transition(db, collection_name: str, kind: str, doc: dict, nxt: str, now_iso: str) -> bool:
    result = await db[collection_name].update_one(
        _transition_guard(doc, kind),
        {"$set": {"status": nxt, "updated_at": now_iso}},
    )
    if getattr(result, "matched_count", 0) != 1:
        logger.info("[scheduler] status %s %s skipped, changed in parallel", kind, doc.get("id"))
        return False
    # Live-Meldungen (#1801): Turnier und Event nach jedem Statuswechsel neu nachschlagen.
    from services.change_events import reset_scope_cache

    reset_scope_cache()
    return True


async def _transition_tournament(db, stale: dict, now: datetime, now_iso: str) -> bool:
    """Turniere wechseln unter derselben Schreibsperre wie die Turnierleitung und mit frisch gelesenem Stand."""
    from services.mutation_lock import MutationLockBusy, mutation_lock, tournament_write_resource
    try:
        async with mutation_lock(db, tournament_write_resource(stale["id"]), wait_seconds=STATUS_LOCK_WAIT_SECONDS):
            doc = await db.tournaments.find_one({"id": stale["id"]}, {"_id": 0})
            nxt = _next_status(doc, now, "tournament") if doc else None
            if not nxt or nxt == doc.get("status"):
                return False
            if not await _prepare_tournament_transition(db, doc, nxt):
                return False
            if not await _write_transition(db, "tournaments", "tournament", doc, nxt, now_iso):
                return False
    except MutationLockBusy:
        logger.info("[scheduler] status tournament %s skipped, tournament busy", stale.get("id"))
        return False
    await _discord_status_changed(db, doc, nxt)
    # Turnier-Meldungen (#1209): auch der Start nach Zeitplan sagt „Der Turnierbaum ist da“.
    from services import tournament_progress
    await tournament_progress.status_changed(db, doc["id"], doc.get("status"), nxt)
    return True


async def _close_due_checkins(db, now: datetime) -> int:
    """Check-in-Ende (#1551): je Turnier, dessen „Check-in endet“ vorbei ist, einmal den Baum aus den Eingecheckten
    bauen - unter derselben Schreibsperre wie die Turnierleitung. ``check_in_closed_at`` macht es einmalig."""
    from routes.tournament_lifecycle_routes import close_check_in
    from services.mutation_lock import MutationLockBusy, mutation_lock, tournament_write_resource

    closed = 0
    cursor = db.tournaments.find({"status": "check_in"}, {"_id": 0, "id": 1, "check_in_until": 1, "check_in_closed_at": 1})
    stale_docs = [doc async for doc in cursor if not doc.get("check_in_closed_at")]
    for stale in stale_docs:
        until = _parse_dt(stale.get("check_in_until"))
        if not until or now <= until:
            continue
        try:
            async with mutation_lock(db, tournament_write_resource(stale["id"]), wait_seconds=STATUS_LOCK_WAIT_SECONDS):
                doc = await db.tournaments.find_one({"id": stale["id"]}, {"_id": 0})
                if not doc or doc.get("status") != "check_in" or doc.get("check_in_closed_at"):
                    continue
                await close_check_in(db, doc, None)
                closed += 1
        except MutationLockBusy:
            logger.info("[scheduler] check-in close %s skipped, tournament busy", stale.get("id"))
    return closed


async def _safe_status_transitions():
    try:
        from database import get_db
        from models import now_utc
        db = get_db()
        now = datetime.now(timezone.utc)
        now_iso = now_utc().isoformat()
        changed = await _close_due_checkins(db, now)
        for collection_name, kind in (("tournaments", "tournament"), ("f1_challenges", "f1"), ("events", "event")):
            cursor = db[collection_name].find(
                {"status": {"$in": ["scheduled", "registration_open", "registration_closed", "check_in", "checkin_open", "live"]}},
                {"_id": 0},
            )
            async for doc in cursor:
                nxt = _next_status(doc, now, kind)
                if not nxt or nxt == doc.get("status"):
                    continue
                if kind == "tournament":
                    changed += await _transition_tournament(db, doc, now, now_iso)
                elif await _write_transition(db, collection_name, kind, doc, nxt, now_iso):
                    changed += 1
                    if kind == "f1":
                        # Neue Turniere (#3298): auch die Fast Lap meldet „Anmeldung offen“ für gewählte Spiele.
                        from services.tournament_openings import notify_f1_status
                        await notify_f1_status(db, doc["id"], doc.get("status"), nxt)
        if changed:
            logger.info(f"[scheduler] status_transitions changed={changed}")
    except Exception as exc:
        _log_task_failure("status_transitions", exc)


def allowed_jobs() -> set[str] | None:
    """Nur ausgewählte Jobs (#1609): ``SCHEDULER_JOBS=result_holds,draw_show`` legt nur diese an - etwa im Abnahme-Stand,
    wo Mails, Discord und Erinnerungen aus bleiben, gehaltene Ergebnisse und die Show-Auslosung aber laufen sollen.
    Leer oder nicht gesetzt: alle Jobs. ``DISABLE_SCHEDULER=true`` schaltet weiter alles ab."""
    from services.outbound_guard import scheduler_job_selection

    return scheduler_job_selection()


def start_scheduler() -> AsyncIOScheduler:
    global _scheduler
    if _scheduler:
        return _scheduler
    wiring.ensure()  # Anmeldungen beim Import (#1420), siehe services/bootstrap.py
    sched = AsyncIOScheduler(timezone="UTC")
    sched.add_job(_single_replica("mail_queue", _safe_mail_queue), IntervalTrigger(seconds=30), id="mail_queue",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("match_reminders", _safe_match_reminders), IntervalTrigger(minutes=5), id="match_reminders",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("tournament_reminders", _safe_tournament_reminders), IntervalTrigger(seconds=60), id="tournament_reminders",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("heat_rebuilds", _safe_heat_rebuilds), IntervalTrigger(seconds=60), id="heat_rebuilds",
                  replace_existing=True)
    sched.add_job(_single_replica("scheduled_news", _safe_scheduled_news), IntervalTrigger(seconds=60), id="scheduled_news",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("prize_expiry", _safe_prize_expiry), IntervalTrigger(minutes=60), id="prize_expiry",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("review_account_expiry", _safe_review_account_expiry), IntervalTrigger(minutes=60),
                  id="review_account_expiry", max_instances=1, coalesce=True)
    sched.add_job(_single_replica("seasons_weather", _safe_seasons_weather), IntervalTrigger(minutes=10), id="seasons_weather",
                  max_instances=1, coalesce=True, next_run_time=datetime.now(timezone.utc) + timedelta(seconds=20))
    sched.add_job(_single_replica("xp_baseline", _safe_xp_baseline), IntervalTrigger(seconds=60), id="xp_baseline",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("achievements_reconcile", _safe_achievements_reconcile), CronTrigger(hour=4, minute=10, timezone="Europe/Vienna"),
                  id="achievements_reconcile", max_instances=1, coalesce=True)
    sched.add_job(_single_replica("google_wallet_sync", _safe_google_wallet_sync, lease_seconds=900.0), CronTrigger(hour=4, minute=40, timezone="Europe/Vienna"),
                  id="google_wallet_sync", max_instances=1, coalesce=True)
    sched.add_job(_single_replica("discord_memberships", _safe_discord_memberships, lease_seconds=900.0), CronTrigger(hour=3, minute=50, timezone="Europe/Vienna"),
                  id="discord_memberships", max_instances=1, coalesce=True)
    sched.add_job(_single_replica("season_rank_snapshots", _safe_season_rank_snapshots), CronTrigger(hour=3, minute=35, timezone="Europe/Vienna"),
                  id="season_rank_snapshots", max_instances=1, coalesce=True)
    # Shop (#1709): Katalogabgleich mit Printful einmal am Tag - je Variante ein Preisaufruf, unter 120 je Minute.
    sched.add_job(_single_replica("shop_catalog_sync", _safe_shop_catalog_sync, lease_seconds=900.0), CronTrigger(hour=5, minute=20, timezone="Europe/Vienna"),
                  id="shop_catalog_sync", max_instances=1, coalesce=True)
    # Shop (#2084): halbe Motiv-Paare nach einem Absturz aufräumen - kurz nach dem Start und dann alle 15 Minuten.
    sched.add_job(_single_replica("shop_pair_sweep", _safe_shop_pair_sweep), IntervalTrigger(minutes=15),
                  id="shop_pair_sweep", max_instances=1, coalesce=True,
                  next_run_time=datetime.now(timezone.utc) + timedelta(seconds=45))
    # Shop (#1710): Mockup-Warteschlange alle 20 Sekunden - gedrosselt auf SHOP_MOCKUP_TASKS_PER_MINUTE Aufgaben.
    sched.add_job(_single_replica("shop_mockups", _safe_shop_mockups, lease_seconds=300.0), IntervalTrigger(seconds=20),
                  id="shop_mockups", max_instances=1, coalesce=True)
    # Shop (#1722): Meldungen zu Bestellungen jede Minute; Zahlungserinnerungen stündlich ab 9 Uhr (Wiener Zeit) bis 20 Uhr.
    sched.add_job(_single_replica("shop_notices", _safe_shop_notices), IntervalTrigger(seconds=60),
                  id="shop_notices", max_instances=1, coalesce=True)
    sched.add_job(_single_replica("club_shirts", _safe_club_shirts, lease_seconds=300.0), IntervalTrigger(minutes=10),
                  id="club_shirts", max_instances=1, coalesce=True)
    sched.add_job(_single_replica("shop_payment_reminders", _safe_shop_payment_reminders, lease_seconds=300.0),
                  CronTrigger(hour="9-20", minute=40, timezone="Europe/Vienna"),
                  id="shop_payment_reminders", max_instances=1, coalesce=True)
    sched.add_job(_single_replica("achievement_of_week", _safe_achievement_of_week), CronTrigger(day_of_week="mon", hour=8, minute=0, timezone="Europe/Vienna"),
                  id="achievement_of_week", replace_existing=True)
    sched.add_job(_single_replica("achievement_recap", _safe_achievement_recap, lease_seconds=900.0), CronTrigger(day_of_week="mon", hour=9, minute=0, timezone="Europe/Vienna"),
                  id="achievement_recap", replace_existing=True)
    sched.add_job(_single_replica("f1_prize_reminders", _safe_f1_prize_reminders), IntervalTrigger(minutes=5), id="f1_prize_reminders",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("birthday_greetings", _safe_birthday_greetings), IntervalTrigger(hours=6), id="birthday_greetings",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("club_birthday", _safe_club_birthday), IntervalTrigger(minutes=10), id="club_birthday",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("spam_digest", _safe_spam_digest), CronTrigger(hour=8, minute=15, timezone="Europe/Vienna"),
                  id="spam_digest", max_instances=1, coalesce=True)
    sched.add_job(_single_replica("club_stats", _safe_club_stats, lease_seconds=300.0), CronTrigger(hour=6, minute=5, timezone="Europe/Vienna"),
                  id="club_stats", max_instances=1, coalesce=True)
    sched.add_job(_single_replica("steam_presence", _safe_steam_presence), IntervalTrigger(seconds=120), id="steam_presence",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("twitch_clips", _safe_twitch_clips, lease_seconds=300.0), IntervalTrigger(hours=1), id="twitch_clips",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("twitch_poll", _safe_twitch_poll), IntervalTrigger(seconds=90), id="twitch_poll",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("dolibarr_sync", _safe_dolibarr_sync, lease_seconds=300.0), IntervalTrigger(minutes=10), id="dolibarr_sync",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("discord_announcements", _safe_discord_announcements), IntervalTrigger(seconds=60), id="discord_announcements",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("achievement_queue", _safe_achievement_queue, lease_seconds=120.0), IntervalTrigger(seconds=30), id="achievement_queue",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("member_announcements", _safe_member_announcements), IntervalTrigger(seconds=60), id="member_announcements",
                  max_instances=1, coalesce=True)
    # Fotos vom Event (#1185): „Die Fotos sind da“ an die Teilnehmer, einmal je Album.
    sched.add_job(_single_replica("event_photo_notices", _safe_event_photo_notices), IntervalTrigger(seconds=60), id="event_photo_notices",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("billing_orders", _safe_billing_orders), IntervalTrigger(seconds=120), id="billing_orders",
                  max_instances=1, coalesce=True)
    # Shop-Produkte als Dolibarr-Produkte SHOP-… anlegen und aktuell halten (#3035); schreibt nur mit dem Schalter.
    sched.add_job(_single_replica("dolibarr_products", _safe_dolibarr_products), IntervalTrigger(minutes=10), id="dolibarr_products",
                  max_instances=1, coalesce=True)
    # Liga-Modus des Spielplaners (#235, #1552): geltende Spieltag-Termine online in Wiener Zeit schreiben,
    # abgelaufene Antwortfristen an die Turnierleitung melden. Vor Ort plant der Planer über „Planen“.
    sched.add_job(_single_replica("matchday_schedule", _safe_matchday_schedule), IntervalTrigger(minutes=15), id="matchday_schedule",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("billing_sync", _safe_billing_sync), IntervalTrigger(minutes=10), id="billing_sync",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("billing_reconcile", _safe_billing_reconcile, lease_seconds=600.0), IntervalTrigger(hours=24), id="billing_reconcile",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("dolibarr_public", _safe_dolibarr_public, lease_seconds=300.0), IntervalTrigger(hours=1), id="dolibarr_public",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("discord_bot_roles", _safe_discord_bot_roles, lease_seconds=300.0), IntervalTrigger(minutes=10), id="discord_bot_roles",
                  max_instances=1, coalesce=True)
    sched.add_job(_safe_discord_bot_watch, IntervalTrigger(minutes=5), id="discord_bot_watch", max_instances=1, coalesce=True)
    sched.add_job(_safe_discord_voice_xp, IntervalTrigger(seconds=60), id="discord_voice_xp", max_instances=1, coalesce=True)
    sched.add_job(_single_replica("discord_scheduled_events", _safe_discord_scheduled_events, lease_seconds=300.0), IntervalTrigger(minutes=5), id="discord_scheduled_events",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("discord_widget", _safe_discord_widget), IntervalTrigger(seconds=60), id="discord_widget",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("discord_embeds", _safe_discord_embeds), IntervalTrigger(seconds=60), id="discord_embeds",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("discord_rank_ups", _safe_discord_rank_ups), IntervalTrigger(seconds=60), id="discord_rank_ups",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("discord_embeds_full", _safe_discord_embeds_full, lease_seconds=300.0), IntervalTrigger(minutes=10), id="discord_embeds_full",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("dolibarr_ballot_watch", _safe_dolibarr_ballot_watch, lease_seconds=60.0), IntervalTrigger(seconds=5),
                  id="dolibarr_ballot_watch", max_instances=1, coalesce=True)
    sched.add_job(_single_replica("youtube_feed", _safe_youtube_feed, lease_seconds=300.0), IntervalTrigger(minutes=15), id="youtube_feed",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("github_releases", _safe_github_releases, lease_seconds=600.0), IntervalTrigger(minutes=10), id="github_releases",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("achievement_sweep", _safe_achievement_sweep, lease_seconds=300.0), IntervalTrigger(minutes=15), id="achievement_sweep",
                  max_instances=1, coalesce=True)
    # Auszeichnungen (#230): nach der Einführung die alten Turniere nachtragen - läuft leer, sobald welche da sind.
    sched.add_job(_single_replica("awards_backfill", _safe_awards_backfill, lease_seconds=600.0), IntervalTrigger(minutes=5), id="awards_backfill",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("dolibarr_pending", _safe_dolibarr_pending), IntervalTrigger(seconds=30), id="dolibarr_pending",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("dolibarr_participations", _safe_dolibarr_participations, lease_seconds=300.0), IntervalTrigger(minutes=10),
                  id="dolibarr_participations", max_instances=1, coalesce=True)
    sched.add_job(_single_replica("jersey_numbers", _safe_jersey_numbers, lease_seconds=300.0), IntervalTrigger(minutes=10),
                  id="jersey_numbers", max_instances=1, coalesce=True)
    sched.add_job(_single_replica("game_server_sync", _safe_game_server_sync), IntervalTrigger(seconds=60), id="game_server_sync",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("mobile_push_receipts", _safe_mobile_push_receipts), IntervalTrigger(minutes=5), id="mobile_push_receipts",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("status_transitions", _safe_status_transitions), IntervalTrigger(seconds=60), id="status_transitions",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("chat_attachment_cleanup", _safe_chat_attachment_cleanup), IntervalTrigger(hours=1), id="chat_attachment_cleanup",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("erasure_file_cleanup", _safe_erasure_file_cleanup), IntervalTrigger(hours=1), id="erasure_file_cleanup",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("proof_photo_retention", _safe_proof_photo_retention, lease_seconds=300.0), IntervalTrigger(hours=1),
                  id="proof_photo_retention", max_instances=1, coalesce=True)
    sched.add_job(_single_replica("ops_retention", _safe_ops_retention, lease_seconds=600.0), IntervalTrigger(hours=24), id="ops_retention", max_instances=1, coalesce=True)
    # Erreichbarkeit und Tageszusammenfassung (#1657).
    sched.add_job(_ops_reachability_job, IntervalTrigger(seconds=60), id="ops_reachability",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("ops_daily_summary", _safe_ops_daily_summary), IntervalTrigger(minutes=15), id="ops_daily_summary",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("ops_checks", _safe_ops_checks), IntervalTrigger(minutes=5), id="ops_checks",
                  max_instances=1, coalesce=True)
    # Braucht Aufmerksamkeit (#1160): fehlende Ergebnisse und defekte Stationen - jede Minute nachsehen.
    sched.add_job(_single_replica("match_attention", _safe_match_attention, lease_seconds=120.0), IntervalTrigger(seconds=60), id="match_attention",
                  max_instances=1, coalesce=True)
    # Ruhezeit (#1206): Sammelmeldung nach dem Ende - alle 5 Minuten nachsehen.
    sched.add_job(_single_replica("quiet_digest", _safe_quiet_digest, lease_seconds=240.0), IntervalTrigger(minutes=5), id="quiet_digest",
                  max_instances=1, coalesce=True)
    # Sammel-Mail (#1662): alle 10 Minuten nachsehen, wessen Termin begonnen hat.
    sched.add_job(_single_replica("mail_digest", _safe_mail_digest, lease_seconds=540.0), IntervalTrigger(minutes=10), id="mail_digest",
                  max_instances=1, coalesce=True)
    # Ergebnisse mit „Rückgängig“ (#1156): nach 10 Sekunden veröffentlichen, auch nach einem Neustart.
    sched.add_job(_single_replica("result_holds", _safe_result_holds, lease_seconds=60.0), IntervalTrigger(seconds=5), id="result_holds",
                  max_instances=1, coalesce=True)
    # Fristen im Spiel (#1551): „nicht erschienen“ vorschlagen, Ergebnisse nach Frist gelten lassen - jede Minute.
    sched.add_job(_single_replica("match_deadlines", _safe_match_deadlines, lease_seconds=120.0), IntervalTrigger(seconds=60),
                  id="match_deadlines", max_instances=1, coalesce=True)
    # Show-Auslosung (#1590): erinnern und nach der Frist selbst auslosen - jede Minute.
    sched.add_job(_single_replica("draw_show", _safe_draw_show, lease_seconds=120.0), IntervalTrigger(seconds=60),
                  id="draw_show", max_instances=1, coalesce=True)
    # Liga im Discord (#1642): fertige Spieltage und das Saisonende melden - alle 15 Minuten, nie doppelt (league_discord_posts).
    sched.add_job(_single_replica("league_discord", _safe_league_discord, lease_seconds=300.0), IntervalTrigger(minutes=15),
                  id="league_discord", max_instances=1, coalesce=True)
    # Matchräume im Discord (#1672): anlegen, archivieren, löschen - alle 5 Minuten, nie doppelt (discord_match_rooms).
    sched.add_job(_single_replica("match_rooms", _safe_match_rooms, lease_seconds=240.0), IntervalTrigger(minutes=5),
                  id="match_rooms", max_instances=1, coalesce=True)
    # Startrechte der Liga (#1627, F.2a): Fristen und Nachrücken - alle 15 Minuten, jede Season unter ihrer eigenen Sperre.
    sched.add_job(_single_replica("league_start_rights", _safe_league_start_rights, lease_seconds=300.0), IntervalTrigger(minutes=15),
                  id="league_start_rights", max_instances=1, coalesce=True)
    # Zu wenige für den Spielplan (#2607, Nr. 302): nach Anmeldeschluss einmal je Season an die Leitung - alle 30 Minuten.
    sched.add_job(_single_replica("league_season_shortfall", _safe_league_season_shortfall, lease_seconds=300.0), IntervalTrigger(minutes=30),
                  id="league_season_shortfall", max_instances=1, coalesce=True)
    # Mindestanzahl bei Events (#2614): nach der Frist einmal je Event und Frist an die Turnierleitung - alle 15 Minuten.
    sched.add_job(_single_replica("event_minimum_shortfall", _safe_event_minimum_shortfall, lease_seconds=300.0), IntervalTrigger(minutes=15),
                  id="event_minimum_shortfall", max_instances=1, coalesce=True)
    # Strichliste mit Bestand (#2655): Lagerbewegungen zeitnah buchen; die Zeilen selbst haben zusätzlich eine eigene Frist.
    sched.add_job(_single_replica("event_tally_stock", _safe_event_tally_stock, lease_seconds=120.0), IntervalTrigger(seconds=10),
                  id="event_tally_stock", max_instances=1, coalesce=True)
    # Abstimmungen am Event (#2627): abgelaufene einfrieren - jede Minute, nie doppelt.
    sched.add_job(_single_replica("event_poll_freeze", _safe_event_poll_freeze, lease_seconds=120.0), IntervalTrigger(seconds=60),
                  id="event_poll_freeze", max_instances=1, coalesce=True)
    # Erinnerung vor Fristende (#2618): alle 5 Minuten wie match_reminders, je Person und Abstimmung einmal.
    sched.add_job(_single_replica("event_poll_reminders", _safe_event_poll_reminders, lease_seconds=240.0), IntervalTrigger(minutes=5),
                  id="event_poll_reminders", max_instances=1, coalesce=True)
    # Saisonende-Moment (#1639): ausgelassene Abgleiche nachholen - alle 5 Minuten, nie doppelt (Sperre und Marke je Season).
    sched.add_job(_single_replica("league_moments", _safe_league_moments, lease_seconds=300.0), IntervalTrigger(minutes=5),
                  id="league_moments", max_instances=1, coalesce=True)
    # Veto der Liga (#1618, D.3): 60 Sekunden je Schritt - alle 10 Sekunden nachsehen, ob eine Frist abgelaufen ist.
    sched.add_job(_single_replica("league_veto", _safe_league_veto, lease_seconds=60.0), IntervalTrigger(seconds=10),
                  id="league_veto", max_instances=1, coalesce=True)
    # Bildprüfung (#415): Sammler für alles, was die sofortige Prüfung nach dem Upload nicht erwischt hat.
    sched.add_job(_single_replica("media_scan", _safe_media_scan, lease_seconds=120.0), IntervalTrigger(seconds=20), id="media_scan",
                  max_instances=1, coalesce=True)
    sched.add_job(_single_replica("media_scan_purge", _safe_media_scan_purge, lease_seconds=300.0), IntervalTrigger(hours=24), id="media_scan_purge",
                  max_instances=1, coalesce=True)
    # Community, Teams und Rückblicke (Meilenstein 69): tägliche Fragen und Erinnerungen in Wiener Zeit.
    sched.add_job(_single_replica("feedback_requests", _safe_feedback_requests, lease_seconds=600.0), CronTrigger(hour=10, minute=5, timezone="Europe/Vienna"),
                  id="feedback_requests", max_instances=1, coalesce=True)
    sched.add_job(_single_replica("helper_reminders", _safe_helper_reminders, lease_seconds=900.0), CronTrigger(hour=17, minute=0, timezone="Europe/Vienna"),
                  id="helper_reminders", max_instances=1, coalesce=True)
    # Dienstplan (#2635, Stufe 2): am Vortag um 17 Uhr Wiener Zeit und alle fünf Minuten für „kurz vor Beginn“.
    sched.add_job(_single_replica("duty_reminders_day", _safe_duty_reminders_day, lease_seconds=900.0),
                  CronTrigger(hour=17, minute=0, timezone="Europe/Vienna"), id="duty_reminders_day", max_instances=1, coalesce=True)
    sched.add_job(_single_replica("duty_reminders_soon", _safe_duty_reminders_soon, lease_seconds=240.0), IntervalTrigger(minutes=5),
                  id="duty_reminders_soon", max_instances=1, coalesce=True)
    sched.add_job(_single_replica("event_day_before", _safe_event_day_before, lease_seconds=900.0),
                  CronTrigger(hour=17, minute=0, timezone="Europe/Vienna"), id="event_day_before", max_instances=1, coalesce=True)
    sched.add_job(_single_replica("year_review_notices", _safe_year_review_notices, lease_seconds=900.0), CronTrigger(hour=10, minute=15, timezone="Europe/Vienna"),
                  id="year_review_notices", max_instances=1, coalesce=True)
    # Jobs zu festen Uhrzeiten holen einen Lauf in der Schreibpause nach, statt ihn bis morgen auszulassen (#1009).
    for planned in sched.get_jobs():
        if isinstance(planned.trigger, CronTrigger) and hasattr(planned.func, "catch_up"):
            planned.func.catch_up = True
    allowed = allowed_jobs()
    if allowed is not None:
        known = {job.id for job in sched.get_jobs()}
        for job_id in known - allowed:
            sched.remove_job(job_id)
        if allowed - known:
            logger.warning("[scheduler] SCHEDULER_JOBS nennt unbekannte Jobs: %s", ", ".join(sorted(allowed - known)))
    sched.start()
    _scheduler = sched
    scheduler_state.set_running(sched)
    if allowed is None:
        logger.info("[scheduler] started (mail_queue 30s · match_reminders 5m · tournament_reminders 60s · scheduled_news 60s · prize_expiry 60m · f1_prize_reminders 5m · birthday 6h · twitch 90s · game_server_sync 60s · mobile_push_receipts 5m)")
    else:
        logger.info("[scheduler] started (nur Auswahl: %s)", ", ".join(sorted(job.id for job in sched.get_jobs())))
    return sched


def stop_scheduler():
    global _scheduler
    if _scheduler:
        with suppress(Exception):
            _scheduler.shutdown(wait=False)
        _scheduler = None
        scheduler_state.set_running(None)
