"""Vorschau jeder Meldungsart (#583): dieselben Funktionen wie die echte Meldung, mit Beispieldaten.

Wer im Admin an Discord-Meldungen dreht, will sehen, wie sie im Discord aussehen - ohne die
Community damit zu behelligen. Der Katalog hier baut jede Meldungsart, die die Website kennt, über
genau die Funktionen, die auch die echte Meldung bauen (``discord_announcements``, ``discord_dm``,
``ops_alerts``): aus den letzten echten Daten, wenn es welche gibt (letzte öffentliche News, nächstes
Event, letztes öffentliches Turnier, letzte Fast-Lap-Challenge), sonst aus festen Beispielen.
Personen heißen in den Beispielen immer „Paula“ - nie echte Namen.

Auf Knopfdruck geht das Embed echt raus: in den **Testkanal** (privates Ziel ``test`` - fällt nie auf
einen öffentlichen Kanal zurück; fehlt er, wird nichts gesendet) oder als **Direktnachricht an den
Admin selbst** (sein verknüpftes Discord-Konto). Beides trägt den Vermerk „Test · nicht an die
Community“ und steht im Versand-Log mit ``test: True`` - zählt also nicht als Meldung.
"""
from __future__ import annotations

from services.club_name import CLUB_NAME
from services.brand_colors import BRAND_INT
from datetime import date, timedelta

from database import get_db
from models import new_id, now_utc
from services.date_text import format_moment

GROUPS = (
    {"key": "public", "label": "Öffentliche Kanäle"},
    {"key": "members", "label": "Mitglieder (privat)"},
    {"key": "board", "label": "Vorstand (privat)"},
    {"key": "ops", "label": "Betrieb (privat)"},
    {"key": "dm", "label": "Direktnachrichten"},
)
TEST_FOOTER = "Test · nicht an die Community"
SAMPLE_NAME = "Paula"
SOURCE_EXAMPLE = "Beispiel"
# Turnier-Threads (#572): die erste Meldung steht im Kanal und öffnet den Thread, alles Weitere steht darin.
PLACE_OPENS_THREAD = "im Kanal · öffnet den Turnier-Thread"
PLACE_IN_THREAD = "im Turnier-Thread"


def _example_news() -> dict:
    return {"id": "beispiel-news", "slug": "sommerfest", "title": "Sommerfest am Vereinsplatz",
            "excerpt": "Grillen, Turniere auf der Leinwand und die Siegerehrung der Saison – alle Mitglieder und Freunde sind eingeladen.",
            "visibility": "public", "published": True}


def _example_event() -> dict:
    start = (now_utc() + timedelta(days=14)).replace(hour=16, minute=0, second=0, microsecond=0)
    return {"id": "beispiel-event", "slug": "lan-party", "name": "LAN-Party im Vereinsheim",
            "short_description": "Zwei Tage zocken, Turniere und Pizza – bring deinen Rechner mit.",
            "start_date": start.isoformat(), "location": "Vereinsheim", "city": "Wien",
            "has_registration": True, "max_participants": 24, "status": "scheduled", "visibility": "public"}


def _example_tournament() -> dict:
    return {"id": "beispiel-turnier", "slug": "sommer-cup", "title": "Sommer-Cup", "description": "Das Vereinsturnier der Saison – offen für alle Mitglieder.",
            "format": "double_elimination", "format_label": "Double Elimination", "max_participants": 16, "visibility": "public", "is_public": True}


def _example_challenge() -> dict:
    return {"id": "beispiel-challenge", "slug": "spa-time-attack", "title": "Spa Time Attack"}


# Direktnachrichten (#567, #568): eine Beispiel-Benachrichtigung je Thema, gebaut wie im Betrieb.
DM_SAMPLES = (
    ("notify.match_reminder", "Match-Erinnerung", {"kind": "match_reminder", "title": "Dein Match startet in 15 Minuten",
                                                    "body": "Sommer-Cup · Runde 2 · Team Lions gegen Team Falcons", "url": "/tournaments/sommer-cup"}),
    ("notify.tournament_checkin", "Turnier: Check-in", {"kind": "tournament_checkin", "title": "Check-in für den Sommer-Cup ist offen",
                                                         "body": "Bis 17:45 Uhr einchecken, sonst rückt der Ersatz nach.", "url": "/tournaments/sommer-cup"}),
    ("notify.prize_pending", "Gewinn bereit", {"kind": "prize_pending", "title": "Dein Gewinn liegt bereit",
                                                "body": "Sommer-Cup · 2. Platz – Abholung beim nächsten Vereinsabend.", "url": "/mein-bereich/rechnungen?tab=gewinne"}),
    ("notify.achievement", "Erfolg-Gratulation", {"kind": "achievement", "title": "Erfolg freigeschaltet", "body": "Erste Bestzeit",
                                                   "url": "/profile?tab=achievements",
                                                   "meta": {"awards": [{"name": "Erste Bestzeit", "group": "Fast Lap", "points": 25}], "points": 25, "level": 2}}),
    ("notify.membership_update", "Vereinsmitgliedschaft", {"kind": "membership_update", "title": "Willkommen im Verein!",
                                                            "body": "Dein Antrag ist angenommen – der Mitgliederbereich ist ab jetzt offen.", "url": "/member-area"}),
    ("notify.direct_message", "Nachricht (nur der Hinweis)", {"kind": "direct_message", "title": "Neue Nachricht von Leon",
                                                               "body": "Hey, hast du heute Abend Zeit für ein Match?", "url": "/messages"}),
    ("notify.news_member", "Vereinsintern: News", {"kind": "news_member", "title": "Neue interne News: Jahreshauptversammlung",
                                                     "body": "Einladung und Tagesordnung stehen im Mitgliederbereich.", "url": "/news/jahreshauptversammlung"}),
)


def _example_bracket() -> tuple[list[dict], list[dict], list[dict]]:
    """Ein kleines K.-o.-Bracket mit vier Teilnehmern - Halbfinale gespielt, Finale gewertet. Nur Beispielnamen."""
    from services.competition_snapshot import adapt_stage_matches

    def match(mid, rnd, order, a, b, score):
        slots = [{"slot": 1, "registration_id": a, "status": "filled"}, {"slot": 2, "registration_id": b, "status": "filled"}]
        results = [{"registration_id": a, "rank": 1 if score[0] > score[1] else 2, "score": score[0]},
                   {"registration_id": b, "rank": 1 if score[1] > score[0] else 2, "score": score[1]}]
        return {"id": mid, "tournament_id": "beispiel", "stage_id": "s1", "stage_number": 1, "round": rnd, "order": order, "section": "wb",
                "match_key": mid.upper(), "slots": slots, "results": results, "advancement": [], "status": "completed", "scheduled_at": None}

    raw = [match("a", 1, 1, "r1", "r2", (2, 1)), match("b", 1, 2, "r3", "r4", (0, 2)), match("c", 2, 1, "r1", "r4", (3, 2))]
    stages = [{"id": "s1", "tournament_id": "beispiel", "number": 1, "name": "Playoffs", "stage_type": "single_elimination"}]
    registrations = [{"id": "r1", "display_name": SAMPLE_NAME}, {"id": "r2", "display_name": "Leon"}, {"id": "r3", "display_name": "Mira"},
                     {"id": "r4", "display_name": "Kai"}]
    return adapt_stage_matches(raw), stages, registrations


def _example_matchday() -> dict:
    def side(rid, name, score=None):
        return {"registration_id": rid, "name": name, "score": score}

    return {"league": "Beispiel-Liga", "season": "Season 1", "division": "Liga 1", "number": 3,
            "matches": [{"done": True, "status": "completed", "home": side("a", "Team Nord", 2), "away": side("b", "Team Süd", 1)},
                        {"done": True, "status": "completed", "home": side("c", "Team West", 0), "away": side("d", "Team Ost", 0)}],
            "open": 0, "table": [{"rank": 1, "display_name": "Team Nord", "points": 9, "zone": None},
                                 {"rank": 2, "display_name": "Team West", "points": 6, "zone": None}],
            "table_rows": 2, "url": "/liga"}


def _example_season_end() -> dict:
    return {"league": "Beispiel-Liga", "season": "Season 1", "champions": [{"name": "Team Nord"}], "pages": [], "url": "/liga"}


async def _latest_public(collection, query: dict, sort: list) -> dict | None:
    from discord_service import should_post_to_public_discord

    for item in await collection.find(query, {"_id": 0}).sort(sort).to_list(5):
        if should_post_to_public_discord(item):
            return item
    return None


async def sample_catalog(db=None, guild_id: str | None = None) -> list[dict]:
    """Jede Meldungsart mit Embed, Ziel, Herkunft der Daten und ob das Ereignis eingeschaltet ist. Mit ``guild_id``
    (#625): wohin sie auf diesem Server ginge - auf einem Unterserver nur öffentliche Ziele."""
    from discord_service import EVENTS, _get_discord_config, build_embed, event_enabled, resolve_buttons, resolve_target
    from services.discord_announcements import (EVENT_PUBLIC_STATUSES, TOURNAMENT_STATUS, board_message, designed_event, designed_news,
                                                designed_tournament, event_message, fast_lap_message, news_message, stream_live_message)
    from services.discord_dm import dm_buttons, dm_content
    from services.notification_preferences import NOTIFICATION_KIND_CATEGORY
    from services.ops_alerts import RED, check_red_message, error_group_message
    from services.discord_bracket import bracket_embed
    from services.discord_links import _public_base_url
    from services.discord_style import house_style
    from services.league_discord import matchday_message, season_end_message

    db = db if db is not None else get_db()
    cfg = await _get_discord_config()
    guild = await db.discord_guilds.find_one({"guild_id": str(guild_id)}, {"_id": 0}) if guild_id else None
    entries: list[dict] = []

    async def add(key: str, label: str, group: str, message: dict, *, target: str, source_text: str, source: str = "example", place: str | None = None):
        # Gestaltet (#866 Teil 2): so, wie es hinausgeht - eigene Fassung oder Standard der Gestaltung.
        embed = message.get("embed") or await build_embed(message["title"], message.get("description") or "", color=message.get("color") or BRAND_INT,
                                                          url=message.get("url"), fields=message.get("fields"), image_url=message.get("image_url"),
                                                          footer=message.get("footer"))
        # Vereinsstil (#2785): die Vorschau zeigt, was der Bot beim Senden dazugibt - Akzent, Löwe, Fußzeile, Zeit.
        embed = await house_style(embed)
        entry = {"key": key, "label": label, "group": group, "target": target, "source": source, "source_text": source_text,
                 "embed": embed, "buttons": await resolve_buttons(message.get("buttons")), "dm": target == "dm", "message": message}
        if place:
            entry["place"] = place
        if target != "dm":
            resolved = resolve_target(cfg, target, guild)
            entry["delivers_to"] = resolved["target"] if resolved["channel_id"] else None
            if resolved.get("error") == "private_on_sub":
                entry["only_main"] = True
            event_key = message.get("event_key")
            entry["enabled"] = event_enabled(cfg, event_key) if event_key in EVENTS else True
        entries.append(entry)

    # Öffentliche Kanäle: aus den letzten echten Daten, wenn es welche gibt.
    post = await _latest_public(db.news_posts, {"published": True}, [("published_at", -1)])
    await add("news.published", EVENTS["news.published"]["label"], "public", await designed_news(db, post or _example_news()), target="news",
              source="latest" if post else "example", source_text=f"aus der letzten News „{post.get('title')}“" if post else SOURCE_EXAMPLE)
    event = await _latest_public(db.events, {"status": {"$in": list(EVENT_PUBLIC_STATUSES)}, "start_date": {"$gte": now_utc().isoformat()}}, [("start_date", 1)])
    await add("event.announced", EVENTS["event.announced"]["label"], "public", await designed_event(db, event or _example_event()), target="events",
              source="latest" if event else "example", source_text=f"aus dem nächsten Event „{event.get('name') or event.get('title')}“" if event else SOURCE_EXAMPLE)
    tournament = await _latest_public(db.tournaments, {}, [("created_at", -1)])
    game = await db.games.find_one({"id": tournament.get("game_id")}, {"_id": 0, "name": 1, "logo_url": 1, "short_name": 1, "display_name": 1, "discord_emoji_name": 1}) if tournament and tournament.get("game_id") else None
    if not game and not tournament:
        game = {"name": "Rocket League"}
    for status in TOURNAMENT_STATUS:
        key = f"tournament.{status}"
        opens = status == "registration_open"
        await add(key, EVENTS[key]["label"], "public", await designed_tournament(db, tournament or _example_tournament(), status, game, in_thread=not opens),
                  target="events", source="latest" if tournament else "example", place=PLACE_OPENS_THREAD if opens else PLACE_IN_THREAD,
                  source_text=f"aus dem Turnier „{tournament.get('title')}“" if tournament else SOURCE_EXAMPLE)
    challenge = await db.f1_challenges.find_one({}, {"_id": 0}, sort=[("created_at", -1)])
    await add("f1.new_leader", EVENTS["f1.new_leader"]["label"], "public",
              fast_lap_message(challenge or _example_challenge(), driver=SAMPLE_NAME, track="Spa-Francorchamps", time_text="1:42.318", previous_text="1:42.905"),
              target="events", source="latest" if challenge else "example",
              source_text=f"aus der Challenge „{challenge.get('title')}“ mit Beispielzeit" if challenge else SOURCE_EXAMPLE)

    # „Turnier live“ (#579): ein Teilnehmer streamt - Beispielstream, das Turnier wie oben.
    await add("tournament.stream_live", EVENTS["tournament.stream_live"]["label"], "public",
              stream_live_message(tournament or _example_tournament(), {"display_name": SAMPLE_NAME, "title": "Finale – wir holen den Cup!", "game_name": (game or {}).get("name") or "Rocket League",
                                                                         "viewer_count": 12, "stream_url": "https://www.twitch.tv/paula", "thumbnail_url": None}),
              target="events", source_text=SOURCE_EXAMPLE, place=PLACE_IN_THREAD)

    # Bracket und Liga (#2785): dieselben Funktionen wie die angehefteten Nachrichten, mit festen Beispielen.
    origin = await _public_base_url()
    sample_tournament = {"id": "beispiel", "slug": "sommer-cup", "title": "Sommer-Cup"}
    matches, stages, registrations = _example_bracket()
    await add("bracket.live", "Bracket (angeheftet, während des Turniers)", "public",
              bracket_embed(sample_tournament, matches, stages, registrations, origin), target="events", source_text=SOURCE_EXAMPLE, place=PLACE_IN_THREAD)
    await add("bracket.final", "Bracket: Endstand", "public",
              bracket_embed(sample_tournament, matches, stages, registrations, origin, final=True), target="events", source_text=SOURCE_EXAMPLE,
              place=PLACE_IN_THREAD)
    await add("league.matchday", "Liga: Spieltag fertig", "public", matchday_message(_example_matchday()), target="events", source_text=SOURCE_EXAMPLE)
    await add("league.season_end", "Liga: Saisonende", "public", season_end_message(_example_season_end()), target="events", source_text=SOURCE_EXAMPLE)

    # Vereinsgeburtstag (#644): der Gruß aus den Saison-Texten, die Jahre beim nächsten Gründungstag (sonst ein Beispiel).
    from services import club_birthday, founding, seasons

    founded_on = (await founding.founding(db))["founded_on"]
    today = now_utc().date()
    next_years = 8
    if founded_on:
        born = date.fromisoformat(founded_on)
        next_years = (founding.years_on(founded_on, today) or 0) + (0 if (today.month, today.day) == (born.month, born.day) else 1)
    stored = await db.settings.find_one({"id": seasons.SETTINGS_ID}, {"_id": 0}) or {}
    texts = seasons.render_texts("club_birthday", seasons.merge_settings(stored)["seasons"]["club_birthday"]["texts"], {"years": next_years})
    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0, "club_name": 1}) or {}
    title, text = club_birthday.discord_message({"data": {"years": next_years}, "texts": texts}, branding.get("club_name") or CLUB_NAME)
    await add("club.birthday", EVENTS["club.birthday"]["label"], "public", {"title": title, "description": text, "color": 0xFFD700, "event_key": "club.birthday"},
              target="community", source="latest" if founded_on else "example",
              source_text=f"mit dem Gründungsdatum {format_moment(born)}" if founded_on else SOURCE_EXAMPLE)

    # Aufstiegs-Meldung (#2238): zwei Beispiel-Aufstiege in einem Fenster, gestaltet wie gesendet.
    from services import discord_design, discord_rank_ups

    _values, rank_rows = discord_design.sample(discord_rank_ups.KIND, "")
    rank_up = await discord_rank_ups.message(db, rank_rows)
    await add(discord_rank_ups.EVENT_KEY, EVENTS[discord_rank_ups.EVENT_KEY]["label"], "public",
              {"title": rank_up["embed"].get("title") or "", "description": rank_up["embed"].get("description") or "", "embed": rank_up["embed"],
               "content": rank_up["content"], "color": rank_up["embed"].get("color"), "event_key": discord_rank_ups.EVENT_KEY},
              target=discord_rank_ups.TARGET, source_text=SOURCE_EXAMPLE)

    # Nur für Mitglieder (#605): in den Mitgliederkanal - die letzte Mitglieder-News, das nächste Mitglieder-Event.
    members_post = await db.news_posts.find_one({"published": True, "visibility": "members"}, {"_id": 0}, sort=[("published_at", -1)])
    await add("news.members", EVENTS["news.members"]["label"], "members", await designed_news(db, members_post or {**_example_news(), "visibility": "members"}),
              target="members", source="latest" if members_post else "example",
              source_text=f"aus der Mitglieder-News „{members_post.get('title')}“" if members_post else SOURCE_EXAMPLE)
    members_event = await db.events.find_one({"visibility": "members", "start_date": {"$gte": now_utc().isoformat()}}, {"_id": 0}, sort=[("start_date", 1)])
    await add("event.members", EVENTS["event.members"]["label"], "members", await designed_event(db, members_event or {**_example_event(), "visibility": "members"}),
              target="members", source="latest" if members_event else "example",
              source_text=f"aus dem Mitglieder-Event „{members_event.get('name') or members_event.get('title')}“" if members_event else SOURCE_EXAMPLE)

    # Vorstand: nie Namen oder Texte - die stehen im Admin. Interne News und Events nur mit Titel, Zeit, Ort (#605).
    await add("news.internal", EVENTS["news.internal"]["label"], "board", news_message({**_example_news(), "title": "Vorstandssitzung: Protokoll online", "visibility": "internal"}),
              target="board", source_text=SOURCE_EXAMPLE)
    await add("event.internal", EVENTS["event.internal"]["label"], "board", event_message({**_example_event(), "name": "Vorstandssitzung", "visibility": "internal"}),
              target="board", source_text=SOURCE_EXAMPLE)
    await add("membership.application", EVENTS["membership.application"]["label"], "board",
              board_message("membership.application", "Ein neuer Antrag wartet auf die Entscheidung des Vorstands."), target="board", source_text=SOURCE_EXAMPLE)
    await add("contact.request", EVENTS["contact.request"]["label"], "board", board_message("contact.request", "Thema: Turniere"), target="board", source_text=SOURCE_EXAMPLE)
    await add("membership.jersey_number", EVENTS["membership.jersey_number"]["label"], "board",
              board_message("membership.jersey_number", "Ein Mitglied möchte eine andere Nummer."), target="board", source_text=SOURCE_EXAMPLE)

    # Betrieb: roter Auto-Check und Serverfehler, wie Betrieb → Alarme sie schickt.
    check = check_red_message({"key": "mail_queue", "label": "Mail-Warteschlange", "value": "3 Mails hängen", "detail": "Seit 20 Minuten kein Versand."},
                              {"at": format_moment(now_utc())})
    await add("ops.check_red", "Auto-Check rot", "ops", {**check, "event_key": "ops_check", "color": RED, "url": "/admin/ops"}, target="ops", source_text=SOURCE_EXAMPLE)
    error = error_group_message({"error_type": "TimeoutError", "method": "GET", "route": "/api/tournaments/{id}/bracket", "message": "Die Datenbank hat nicht geantwortet.",
                                 "status_code": 500, "count": 4})
    await add("ops.error_group", "Serverfehler (5xx)", "ops", {**error, "event_key": "ops_error", "color": RED, "url": "/admin/ops"}, target="ops", source_text=SOURCE_EXAMPLE)

    # Direktnachrichten: dieselbe Funktion wie beim Versand - fremde Nachrichtentexte bleiben draußen.
    for key, label, notification in DM_SAMPLES:
        content = dm_content(notification, NOTIFICATION_KIND_CATEGORY.get(notification["kind"]), name=SAMPLE_NAME)
        await add(key, label, "dm", {**content, "event_key": key, "fields": [], "image_url": None, "buttons": dm_buttons(notification["kind"], content["url"])},
                  target="dm", source_text=SOURCE_EXAMPLE)
    return entries


def public_entries(entries: list[dict]) -> list[dict]:
    """Für die Oberfläche - ohne die Rohdaten der Meldung."""
    return [{k: v for k, v in entry.items() if k != "message"} for entry in entries]


async def send_sample(key: str, via: str, admin: dict) -> dict:
    """Ein Beispiel echt senden: ``via="test"`` in den Testkanal, ``via="dm"`` an den Admin selbst."""
    from discord_service import REASON_TEXTS, build_embed, send_to
    from services.discord_runtime import bot, bot_settings
    from services.discord_dm import discord_link_id

    db = get_db()
    entry = next((row for row in await sample_catalog(db) if row["key"] == key), None)
    if entry is None:
        raise KeyError(key)
    message = entry["message"]
    if via == "test":
        designed = {**message["embed"], "footer": {"text": TEST_FOOTER}} if message.get("embed") else None
        result = await send_to("test", message["title"], message.get("description") or "", color=message.get("color") or BRAND_INT, url=message.get("url"),
                               fields=message.get("fields"), image_url=message.get("image_url"), event_key=f"test.{key}", footer=TEST_FOOTER, test=True,
                               buttons=message.get("buttons"), embed=designed)
        if result.get("ok"):
            from discord_service import target_status
            result["channel_name"] = (await target_status(db)).get("test", {}).get("channel_name")
        return result

    discord_id = await discord_link_id(db, admin["id"])
    if not discord_id:
        return {"ok": False, "reason": "not_linked", "error": REASON_TEXTS["not_linked"], "target": "dm"}
    log = {"id": new_id(), "channel": "discord", "target": "dm", "user_id": admin["id"], "event_key": f"test.{key}", "title": message["title"],
           "status": "skipped", "error": None, "reason": None, "test": True, "created_at": now_utc().isoformat()}
    settings = await db.settings.find_one({"id": "discord"}, {"_id": 0}) or {}
    reason = None
    if not bool(settings.get("enabled", True)):
        reason = "disabled"
    elif not bot_settings(settings)["enabled"]:
        reason = "bot_off"
    if reason:
        log["reason"], log["error"] = reason, REASON_TEXTS[reason]
        await db.email_logs.insert_one(log)
        return {"ok": False, "reason": reason, "error": REASON_TEXTS[reason], "target": "dm"}
    if message.get("embed"):
        embed = {**message["embed"], "footer": {"text": TEST_FOOTER}}
    else:
        embed = await build_embed(message["title"], message.get("description") or "", color=message.get("color") or BRAND_INT, url=message.get("url"),
                                  fields=message.get("fields"), image_url=message.get("image_url"), footer=TEST_FOOTER)
    try:
        result = await bot.send_dm(discord_id, embed, buttons=entry.get("buttons") or [])
    except Exception as exc:  # noqa: BLE001 - ein Discord-Fehler darf nichts abbrechen
        result = {"ok": False, "reason": "error", "error": type(exc).__name__}
    if result.get("ok"):
        log["status"], log["message_id"] = "sent", result.get("message_id")
    else:
        reason = result.get("reason") or "error"
        log["status"] = "skipped" if reason == "bot_offline" else "failed"
        log["reason"] = "dm_forbidden" if reason == "forbidden" else reason
        log["error"] = result.get("error") or REASON_TEXTS.get(log["reason"]) or reason
    await db.email_logs.insert_one(log)
    return {"ok": log["status"] == "sent", "reason": log.get("reason"), "error": log.get("error"), "target": "dm", "message_id": log.get("message_id")}
