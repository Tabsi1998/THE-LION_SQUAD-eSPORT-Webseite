"""MongoDB database connection + index setup."""
import logging
import os
from typing import Any

from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import OperationFailure

logger = logging.getLogger(__name__)

_client = None
_db = None


def get_client():
    global _client
    if _client is None:
        _client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    return _client


def get_db():
    global _db
    if _db is None:
        _db = get_client()[os.environ["DB_NAME"]]
    return _db


async def ensure_event_photo_indexes(db) -> None:
    """Fotos vom Event (#1185, #1186): eindeutige Schlüssel, auf denen „genau einmal“ und die Höchstzahl ruhen.
    Steht hier und nicht in services/event_photos.py, damit database.py nichts aus services braucht (#1420)."""
    await db.gallery_album_notices.create_index([("album_id", 1), ("user_id", 1)], unique=True)
    await db.gallery_submission_quota.create_index([("album_id", 1), ("owner_id", 1)], unique=True)


OPS_EPISODE_OPEN_INDEX = "open_true_unique"


async def ensure_ops_check_indexes(db) -> None:
    """Zustände der Auto-Checks (#2080): ein Abschnitt je Wechsel, 7 Tage nach dem letzten Lauf weg. Höchstens einer
    ist offen - eindeutiger Index nur über ``open: true`` (partiell), geschlossene Abschnitte zählen nie mit, auch nicht
    mit ``open: false``. Die Sperre gegen zwei gleichzeitige Läufe. ``id`` ist eindeutig (der Nachtrag schreibt feste
    Kennungen ``bf-…``).

    Robust beim Start (Codex): Stehen schon mehrere offene Abschnitte da, bleibt nur der jüngste offen. Ein früherer
    Index auf ``open`` (lückenhaft, nur aus lokalen Ständen dieses Branches) wird ersetzt. Scheitert Löschen oder
    Anlegen eines Index, gibt es eine Warnung, keinen Absturz - die Auto-Checks laufen dann ohne die Sperre weiter."""
    episodes = db.ops_check_episodes
    await episodes.create_index([("since", -1)])
    await episodes.create_index([("last_at", -1)])
    await episodes.create_index("expires_at", expireAfterSeconds=0)
    await _index_or_warn(episodes, "id", unique=True, name="id_unique")
    newest = await episodes.find_one({"open": True}, {"_id": 1}, sort=[("last_at", -1), ("_id", -1)])
    if newest:
        await episodes.update_many({"open": True, "_id": {"$ne": newest["_id"]}}, {"$unset": {"open": ""}})
    for name, spec in (await episodes.index_information()).items():
        if name != OPS_EPISODE_OPEN_INDEX and list(spec.get("key") or []) == [("open", 1)]:
            try:
                await episodes.drop_index(name)
            except OperationFailure as exc:
                logger.warning("[indexes] ops_check_episodes: Index %s nicht gelöscht (Fehlercode %s)", name, getattr(exc, "code", None))
    await _index_or_warn(episodes, "open", unique=True, partialFilterExpression={"open": True}, name=OPS_EPISODE_OPEN_INDEX)


async def _index_or_warn(collection, keys, **options) -> bool:
    """Einen Index anlegen; scheitert es, eine Warnung statt eines abgebrochenen Starts."""
    try:
        await collection.create_index(keys, **options)
        return True
    except OperationFailure as exc:
        logger.warning("[indexes] %s: Index %s nicht angelegt (Fehlercode %s)", collection.name, options.get("name") or keys,
                       getattr(exc, "code", None))
        return False


async def ensure_jersey_number_indexes(db) -> None:
    """Wunschnummer je Mitglied (#2034): eine Zeile je Konto, und jede Nummer hält höchstens eine Zeile
    (``number_key`` steht nur, solange die Nummer vergeben ist). Der eindeutige Index ist die Sperre gegen
    gleichzeitige Wahl derselben Nummer."""
    await db.jersey_numbers.create_index("user_id", unique=True, sparse=True)
    await db.jersey_numbers.create_index("number_key", unique=True, sparse=True)
    await db.jersey_number_requests.create_index("id", unique=True)
    await db.jersey_number_requests.create_index([("user_id", 1), ("status", 1)])


async def ensure_username_indexes(db) -> None:
    """Benutzernamen ohne Unterschied der Schreibweise eindeutig (#2700, ``services/usernames.py``): ``username_lower``
    steht nur an Namen, die seither geschrieben wurden - lückenhaft, damit ältere Konten ohne das Feld (auch ein Doppelter
    aus der Zeit davor) den Index nicht verhindern. Keine Migration."""
    await db.users.create_index("username_lower", unique=True, sparse=True)


async def init_indexes():
    db = get_db()
    await ensure_jersey_number_indexes(db)
    # Users
    await db.users.create_index("email", unique=True)
    await db.users.create_index("username", unique=True)
    await ensure_username_indexes(db)
    await db.users.create_index("id", unique=True)
    # Teams
    await db.teams.create_index("id", unique=True)
    await db.teams.create_index("join_code", unique=True, sparse=True)
    await db.teams.create_index("tag")
    await db.dissolved_teams.create_index("id", unique=True)
    await db.dissolved_teams.create_index("leader_id")
    await db.dissolved_teams.create_index("purge_at")
    await db.team_invites.create_index("id", unique=True)
    await db.team_invites.create_index([("team_id", 1), ("user_id", 1), ("status", 1)])
    await db.team_invites.create_index([("user_id", 1), ("status", 1), ("created_at", -1)])
    await db.team_chat_messages.create_index("id", unique=True)
    await db.team_chat_messages.create_index([("team_id", 1), ("created_at", -1)])
    # Games
    await db.games.create_index("id", unique=True)
    await db.games.create_index("slug", unique=True)
    await db.games.create_index("slug_history")
    await db.games.create_index("parent_game_id")
    await db.games.create_index("identity_source_game_id")
    # Map-Bibliothek je Spiel und Map-Pools je Wettbewerb mit Versionen (#1616)
    await db.game_maps.create_index("id", unique=True)
    await db.game_maps.create_index([("game_id", 1), ("slug", 1)], unique=True)
    # Name, Slug und weitere Schreibweisen je Spiel nur einmal (``game_maps.reserve_keys``) - atomar über diesen Index.
    await db.game_map_keys.create_index([("game_id", 1), ("key", 1)], unique=True)
    await db.game_map_keys.create_index("map_id")
    await db.map_pools.create_index("id", unique=True)
    await db.map_pools.create_index([("scope", 1), ("scope_id", 1), ("version", -1)], unique=True)
    await db.map_pools.create_index([("tournament_id", 1), ("scope", 1)])
    await db.map_pools.create_index("game_id")
    # Ausrüstung je Spiel und Sperrlisten mit Versionen (#2218): Name je Spiel und Kategorie nur einmal, Version je Liste nur einmal.
    await db.game_equipment.create_index("id", unique=True)
    await db.game_equipment.create_index([("game_id", 1), ("category", 1), ("name_key", 1)], unique=True)
    await db.game_equipment_categories.create_index("game_id", unique=True)
    await db.loadout_bans.create_index("id", unique=True)
    await db.loadout_bans.create_index([("scope", 1), ("scope_id", 1), ("version", -1)], unique=True)
    await db.loadout_bans.create_index("game_id")
    # Erlaubte Ausrüstung am Spiel (#2287): je Inhalt eine Zeile, Kennung = Fingerabdruck.
    await db.loadout_allowed.create_index("id", unique=True)
    # Maps in Ergebnisblättern der Team-Liga (#1616): nur fürs Löschen einer Map gefragt (``game_maps.in_results``).
    await db.reference_round_results.create_index("matches.maps.map_id", sparse=True)
    await db.reference_round_results.create_index("pending_draft.matches.maps.map_id", sparse=True)
    await db.reference_round_result_revisions.create_index("content.matches.maps.map_id", sparse=True)
    # Game servers
    await db.game_servers.create_index("id", unique=True)
    await db.game_servers.create_index("slug", unique=True)
    await db.game_servers.create_index("slug_history")
    await db.game_servers.create_index("game_id")
    await db.game_servers.create_index([("is_active", 1), ("visibility", 1), ("status", 1)])
    await db.game_servers.create_index([("sync_provider", 1), ("is_active", 1)])
    # Tournaments
    await db.tournaments.create_index("id", unique=True)
    await db.tournaments.create_index("slug", unique=True)
    await db.tournaments.create_index("slug_history")
    await db.tournaments.create_index("creation_key", unique=True, sparse=True)
    await db.tournaments.create_index("status")
    await db.tournaments.create_index("game_id")
    await db.tournaments.create_index("event_id")
    await db.tournaments.create_index("engine_version")
    await db.tournaments.create_index("ruleset_version")
    # Lauf-Umbau (#2033): der Minuten-Job liest fällige Auswertungen und wartende „überfüllt“-Vermerke sortiert
    # (services.heat_rebuild.process_pending_heat_rebuilds) - nur die wenigen Turniere, die so ein Feld tragen.
    await db.tournaments.create_index("heat_rebuild_pending.next_at", sparse=True)
    await db.tournaments.create_index(
        [("heat_rebuild_incomplete.reason", 1), ("heat_rebuild_incomplete.checked_at", 1)], sparse=True)
    # Registrations
    await db.tournament_registrations.create_index("id", unique=True)
    await db.tournament_registrations.create_index([("tournament_id", 1), ("user_id", 1)])
    # Erfolge (#2337): alle Anmeldungen einer Person und die ihrer Teams - ohne Durchlauf durch die ganze Sammlung.
    await db.tournament_registrations.create_index("user_id")
    await db.tournament_registrations.create_index("team_id")
    await db.tournament_registrations.create_index("identity_key", unique=True, sparse=True)
    # Liga Stufe 1 – Co-Teams und Spiele (B), docs/LIGA.md: Anmeldungen je Co-Team, Co-Teams je Captain/Vertreter.
    await db.tournament_registrations.create_index(
        "squad_id", partialFilterExpression={"squad_id": {"$exists": True}})
    # Ein Co-Team je Season nur in einer Staffel - ``<season_id>:<squad_id>``, nur an aktiven Liga-Anmeldungen.
    await db.tournament_registrations.create_index("league_squad_key", unique=True, sparse=True)
    await db.team_squads.create_index("captain_id", sparse=True)
    await db.team_squads.create_index("vice_captain_id", sparse=True)
    # Kein Doppel-Einsatz am selben Spieltag (#1650): Spiele je aufgestellter Person (Mehrfachwert).
    await db.matches_v2.create_index("lineup_user_ids", sparse=True)
    # Aufgabe „Aufstellung nachtragen“ auf der Startseite (#2110): Spiele je Seite ohne Aufstellung (Mehrfachwert).
    await db.matches_v2.create_index("lineups_missing", sparse=True)
    # Veto (#1618, D.3): der Zeit-Job fragt nur laufende Vetos mit abgelaufener Frist.
    await db.matches_v2.create_index([("flow.veto.deadline_at", 1)], name="veto_deadline",
                                     partialFilterExpression={"flow.veto.status": "running"})
    # Liga-Verfahren (#1619, E.2): der Zeit-Job fragt nur Spiele mit offenem Verfahren - Altbestand ohne ``state`` steht nicht im Index.
    await db.matches_v2.create_index("disputes.state", sparse=True, name="procedure_state")
    # Liga-Kader (#2108): die Spiel-ID je Season und Spieler - ein Eintrag je Person und Season.
    await db.league_rosters.create_index([("season_id", 1), ("user_id", 1)], unique=True)
    await db.league_rosters.create_index("user_id")
    # Spiel-ID-Schlüssel (#2249): Wer im Kader eines Spiels eine ID unter einem Schlüssel hat - Zählung vor dem Entfernen.
    await db.league_rosters.create_index("game_id")
    # Spielberechtigung (#2204): Jede Spiel-ID nur einmal je Season - nur Seasons mit ``unique_game_ids`` schreiben ``id_keys``.
    await db.league_rosters.create_index(
        [("season_id", 1), ("id_keys", 1)], unique=True, name="league_roster_unique_id",
        partialFilterExpression={"id_keys": {"$exists": True}})
    # Strafen im Wettbewerb (E.3, docs/LIGA.md): eine Zeile je Strafe; gelesen je Liga (Sperren), je Season (Verwaltung),
    # je Person und je Co-Team (eigene Strafen).
    await db.competition_sanctions.create_index("id", unique=True)
    await db.competition_sanctions.create_index([("league_id", 1), ("season_id", 1)])
    await db.competition_sanctions.create_index("user_id")
    await db.competition_sanctions.create_index("squad_id")
    await db.competition_sanctions.create_index("registration_id")
    # Aufbewahrung (Nr. 136): welche Strafen einen Nachweis halten - der stündliche Job und jede Änderung fragen danach.
    await db.competition_sanctions.create_index("proof_ids", sparse=True)
    # Der eigene Einspruch gegen eine Teamstrafe (Auskunft, Kontolöschung).
    await db.competition_sanctions.create_index("appeal.by", sparse=True)
    await db.league_transfers.create_index("id", unique=True)
    await db.league_transfers.create_index([("season_id", 1), ("status", 1)])
    await db.league_transfers.create_index("user_id")
    await db.league_transfers.create_index(
        [("season_id", 1), ("user_id", 1)], unique=True, name="league_transfer_one_open",
        partialFilterExpression={"status": "pending"})
    # Regelwerk (#1646): je Geltungsbereich jede Nummer einmal und höchstens ein Entwurf; eine Zustimmung je Fassung, Co-Team und Person.
    await db.league_rules.create_index("id", unique=True)
    await db.league_rules.create_index([("scope", 1), ("scope_id", 1), ("version", 1)], unique=True, name="league_rules_version",
                                       partialFilterExpression={"status": "published"})
    await db.league_rules.create_index([("scope", 1), ("scope_id", 1)], unique=True, name="league_rules_one_draft",
                                       partialFilterExpression={"status": "draft"})
    await db.league_rule_consents.create_index([("rule_version_id", 1), ("season_id", 1), ("squad_id", 1), ("user_id", 1)], unique=True)
    await db.league_rule_consents.create_index([("season_id", 1), ("squad_id", 1)])
    await db.league_rule_consents.create_index("user_id")
    # Selbstanmeldung (#2205): ``active_key`` steht nur an offenen Anträgen - je Season und Co-Team höchstens einer.
    await db.league_applications.create_index("id", unique=True)
    await db.league_applications.create_index("active_key", unique=True, sparse=True)
    await db.league_applications.create_index([("season_id", 1), ("status", 1)])
    await db.league_applications.create_index("squad_id")
    await db.league_applications.create_index("applied_by")
    # Events
    await db.events.create_index("id", unique=True)
    await db.events.create_index("slug", unique=True)
    await db.events.create_index("slug_history")
    await db.event_registrations.create_index("id", unique=True)
    await db.event_registrations.create_index([("event_id", 1), ("user_id", 1)], unique=True)
    await db.event_registrations.create_index([("event_id", 1), ("status", 1)])
    # Abstimmung im Event (#2612): eine Stimme je Wähler und Abstimmung - zwei gleichzeitige Stimmen derselben Person
    # treffen dieselbe Zeile. Je Konto für Kontolöschung und Auskunft, je Event fürs Löschen des Events.
    await db.event_polls.create_index("id", unique=True)
    await db.event_polls.create_index("event_id")
    await db.event_poll_votes.create_index([("poll_id", 1), ("voter_key", 1)], unique=True)
    await db.event_poll_votes.create_index("user_id")
    await db.event_poll_votes.create_index("event_id")
    # Getränke-Strichliste (#2616): eine Liste je Event; ein Strich je Zeile, je Tipp eine Kennung - ein Doppeltipp trifft
    # dieselbe Zeile. Je Gast für Summe und „bezahlt“, je Konto für Kontolöschung und Auskunft.
    await db.event_tallies.create_index("event_id", unique=True)
    await db.event_tally_marks.create_index("id", unique=True)
    await db.event_tally_marks.create_index([("event_id", 1), ("tap_id", 1)], unique=True)
    await db.event_tally_marks.create_index([("event_id", 1), ("guest_key", 1), ("created_at", 1)])
    await db.event_tally_marks.create_index("user_id")
    await db.event_tally_payments.create_index([("event_id", 1), ("guest_key", 1)], unique=True)
    await db.event_tally_payments.create_index("user_id")
    await db.event_tally_payments.create_index([("guest_key", 1), ("entries.kind", 1)])   # Getränkekonto (#3328)
    # Startgeld vor Ort (#2869): ein Kassenabschluss je Turnier und Wiener Tag.
    await db.tournament_cash_closings.create_index([("tournament_id", 1), ("day", 1)], unique=True)
    # Bestand aus dem Dolibarr-Lager (#2655): die Ausgangs-Warteschlange - je Strich höchstens eine Abbuchung und eine
    # Rückbuchung; der Job sucht nach Zustand und Zeit, die Anzeige je Lager und Produkt, die Verwaltung je Event.
    await db.event_tally_stock_moves.create_index("id", unique=True)
    await db.event_tally_stock_moves.create_index([("mark_id", 1), ("direction", 1)], unique=True)
    await db.event_tally_stock_moves.create_index([("state", 1), ("created_at", 1)])
    await db.event_tally_stock_moves.create_index([("warehouse_id", 1), ("product_id", 1), ("state", 1)])
    await db.event_tally_stock_moves.create_index([("event_id", 1), ("state", 1), ("created_at", -1)])
    # Abgleich Strich ↔ Buchung: nur Striche, deren Abbuchung bzw. Rücknahme noch nicht vorgemerkt ist (Vermerk am Strich) -
    # der Index bleibt klein, egal wie viele erledigte Striche im Zeitfenster liegen.
    await db.event_tally_marks.create_index("created_at", partialFilterExpression={"stock_out_open": True},
                                            name="created_at_stock_out_open")
    await db.event_tally_marks.create_index("revoked_at", partialFilterExpression={"stock_back_open": True},
                                            name="revoked_at_stock_back_open")
    # Dienstplan für Helfer (#2635): ein Plan je Event; Blöcke je Plan nach Beginn, je Event fürs Löschen des Events, je Person
    # für Kontolöschung, Auskunft und Prüfung (Überschneidung), je veröffentlichter Person für „Mein Dienst“ und den Merker im Menü.
    await db.duty_rosters.create_index("id", unique=True)
    await db.duty_rosters.create_index("event_id", unique=True)
    await db.duty_shifts.create_index("id", unique=True)
    await db.duty_shifts.create_index([("roster_id", 1), ("start_at", 1)])
    await db.duty_shifts.create_index("event_id")
    await db.duty_shifts.create_index("user_id")
    await db.duty_shifts.create_index([("published.user_id", 1), ("published.end_at", 1)])
    # Stufe 2: Erinnerungen suchen veröffentlichte Dienste nach Beginn. Änderungswünsche je Plan (Eingang der Leitung), je Event (Löschen
    # des Events), je Person und Tausch-Ziel (Kontolöschung, Auskunft, „Mein Dienst“), nach Ende des Blocks (Frist für Begründungen) -
    # und höchstens ein offener je Block und Person. Vorlagen für Bereiche: der Name ist eindeutig.
    await db.duty_shifts.create_index("published.start_at")
    await db.duty_requests.create_index("id", unique=True)
    await db.duty_requests.create_index([("roster_id", 1), ("status", 1)])
    await db.duty_requests.create_index("event_id")
    await db.duty_requests.create_index("user_id")
    await db.duty_requests.create_index("swap_user_id")
    await db.duty_requests.create_index("block.end_at")
    await db.duty_requests.create_index([("shift_id", 1), ("user_id", 1)], unique=True, partialFilterExpression={"open": True},
                                        name="duty_requests_one_open")
    await db.duty_area_templates.create_index("id", unique=True)
    await db.duty_area_templates.create_index("name_key", unique=True)
    # Schichten (#2718): Schicht-Sätze mit eindeutigem Namen; Schicht-Wünsche je Plan, Person und Tag genau einer (auch wer eingeladen
    # ist), je Person (Kontolöschung, Auskunft, Dienst-Übersicht), je Event (Löschen des Events) und nach Tag (Frist).
    await db.duty_shift_templates.create_index("id", unique=True)
    await db.duty_shift_templates.create_index("name_key", unique=True)
    await db.duty_shift_wishes.create_index("id", unique=True)
    await db.duty_shift_wishes.create_index([("roster_id", 1), ("user_id", 1), ("event_day", 1)], unique=True)
    await db.duty_shift_wishes.create_index([("user_id", 1), ("event_day", 1)])
    await db.duty_shift_wishes.create_index("event_id")
    await db.duty_shift_wishes.create_index("event_day")
    await db.duty_shift_wishes.create_index("invited_by")
    # Nachricht an alle Angemeldeten (#1372): das Protokoll je Event, neueste zuerst.
    await db.event_messages.create_index([("event_id", 1), ("created_at", -1)])
    # Hinweis der Turnierleitung (#1166): je Turnier bzw. Event die neuesten zuerst. Die Sperre gegen Doppelversand ist
    # der feste ``_id`` aus Turnier und Kennung - dafür braucht es keinen eigenen Index.
    await db.tournament_notices.create_index([("tournament_id", 1), ("created_at", -1)])
    await db.tournament_notices.create_index([("event_id", 1), ("created_at", -1)])
    # F1
    await db.f1_challenges.create_index("id", unique=True)
    await db.f1_challenges.create_index("slug", unique=True)
    await db.f1_challenges.create_index("slug_history")
    await db.f1_tracks.create_index("id", unique=True)
    await db.f1_tracks.create_index("challenge_id")
    await db.f1_lap_times.create_index("id", unique=True)
    await db.f1_lap_times.create_index([("challenge_id", 1), ("track_id", 1), ("user_id", 1)])
    # Fast Lap vor Ort (#1585): Versuche je Gast, die Gäste einer Challenge und die Liste „Am Start / Als Nächstes“.
    await db.f1_lap_times.create_index([("challenge_id", 1), ("track_id", 1), ("guest_id", 1)])
    await db.f1_guests.create_index("id", unique=True)
    await db.f1_guests.create_index([("challenge_id", 1), ("number", 1)])
    await db.f1_guests.create_index([("created_at", 1), ("name_expired_at", 1)])
    await db.f1_queue.create_index("id", unique=True)
    await db.f1_queue.create_index([("challenge_id", 1), ("order", 1)])
    # Erfolge II (#613): festgeschriebene Saison-Ranglisten und die täglichen Rang-Schnappschüsse
    await db.season_standings.create_index([("season_id", 1), ("rank", 1)])
    await db.season_standings.create_index([("user_id", 1), ("season_id", 1)])
    await db.season_rank_snapshots.create_index([("season_id", 1), ("user_id", 1), ("day", 1)], unique=True)
    await db.season_rank_snapshots.create_index([("user_id", 1), ("day", 1)])
    await db.f1_lap_times.create_index([("challenge_id", 1), ("track_id", 1), ("time_ms", 1)])
    # Stations
    await db.stations.create_index("id", unique=True)
    await db.stations.create_index("tournament_id")
    await db.stations.create_index([("tournament_id", 1), ("status", 1)])
    # News + sponsors
    await db.news_posts.create_index("id", unique=True)
    await db.news_posts.create_index("slug", unique=True)
    await db.news_posts.create_index("slug_history")
    # News-Entwurf auf Knopfdruck (#1668): höchstens ein Entwurf je Turnier, Fast Lap oder Serie.
    await db.news_posts.create_index("report_source", unique=True, sparse=True)
    await db.sponsors.create_index("id", unique=True)
    # Sponsoring-Bericht (#2723): ein Entwurf je Sponsor, eigene Ergänzungen je Sponsor nach Tag.
    await db.sponsor_reports.create_index("sponsor_id", unique=True)
    await db.sponsor_report_items.create_index("id", unique=True)
    await db.sponsor_report_items.create_index([("sponsor_id", 1), ("day", 1)])
    # Reichweite (#1955): ein Tageszähler je Sponsor, Tag, Art und Quelle.
    await db.sponsor_reach_daily.create_index([("sponsor_id", 1), ("day", 1), ("kind", 1), ("source", 1)], unique=True)
    # Bildzeit am TV (#1955): eine Summe je Sponsor, Tag, Turnier, Event und Art.
    await db.sponsor_airtime_daily.create_index([("sponsor_id", 1), ("day", 1), ("tournament_id", 1), ("event_id", 1), ("kind", 1)], unique=True)
    await db.partners.create_index("id", unique=True)
    await db.references.create_index("id", unique=True)
    await db.references.create_index("game_id")
    await db.references.create_index("status")
    await db.references.create_index([("is_active", 1), ("visibility", 1), ("start_date", -1)])
    # Externe Serien (#1741): Spur, Serie, Termine, Teilnehmer, ein Blatt je Termin samt Revisionen, Stände je Runde,
    # Aliase über alle Serien und Captains je Serie.
    await db.reference_lineages.create_index("id", unique=True)
    await db.reference_lineages.create_index("slug", unique=True)
    await db.reference_lineages.create_index("slug_history")
    await db.reference_lineages.create_index([("is_archived", 1), ("order_index", 1)])
    await db.reference_series.create_index("id", unique=True)
    await db.reference_series.create_index([("lineage_id", 1), ("season_slug", 1)], unique=True)
    await db.reference_series.create_index([("lineage_id", 1), ("season_slug_history", 1)])
    await db.reference_series.create_index("status")
    await db.reference_series.create_index("reference_id")
    await db.references.create_index("series_id")
    # Referenzen bündeln (#1751): je Bündelung ein Eintrag zum Zurücknehmen.
    await db.reference_bundles.create_index("id", unique=True)
    await db.reference_bundles.create_index("created_at")
    await db.reference_rounds.create_index("id", unique=True)
    await db.reference_rounds.create_index([("series_id", 1), ("order", 1)])
    await db.reference_rounds.create_index([("club_day", 1), ("status", 1)])
    # „Läuft gerade“ (#1748): nächster offener Termin je Serie (series_id in …, club_day >= heute).
    await db.reference_rounds.create_index([("series_id", 1), ("club_day", 1)])
    await db.reference_participants.create_index("id", unique=True)
    await db.reference_participants.create_index([("series_id", 1), ("name_normalized", 1)])
    await db.reference_participants.create_index("profile_id")
    # Zuordnung (#1743): offene Namen über alle Serien und die Teilnehmer, die ein Alias zugeordnet hat.
    await db.reference_participants.create_index([("name_normalized", 1), ("link_status", 1)])
    await db.reference_participants.create_index("alias_id")
    await db.reference_round_results.create_index("id", unique=True)
    await db.reference_round_results.create_index("round_id", unique=True)
    await db.reference_round_results.create_index([("series_id", 1), ("status", 1)])
    await db.reference_round_result_revisions.create_index("id", unique=True)
    await db.reference_round_result_revisions.create_index([("result_id", 1), ("version", -1)])
    await db.reference_round_result_revisions.create_index("series_id")
    # Original-Bilder je Termin (#1933): je Termin für Blatt und Serienseite, je Saison die öffentlichen.
    await db.reference_round_originals.create_index("id", unique=True)
    await db.reference_round_originals.create_index([("round_id", 1), ("created_at", 1)])
    await db.reference_round_originals.create_index([("series_id", 1), ("public", 1), ("state", 1)])
    await db.reference_standings.create_index([("series_id", 1), ("round_id", 1), ("scope", 1)], unique=True)
    await db.reference_standings.create_index([("series_id", 1), ("scope", 1), ("round_seq", -1)])
    await db.reference_aliases.create_index("id", unique=True)
    await db.reference_aliases.create_index([("name_normalized", 1), ("game_id", 1)], unique=True)
    await db.reference_aliases.create_index("profile_id")
    await db.reference_series_staff.create_index("id", unique=True)
    await db.reference_series_staff.create_index([("series_id", 1), ("user_id", 1), ("role", 1)], unique=True)
    await db.reference_series_staff.create_index("user_id")
    # Notifications
    await db.notifications.create_index("id", unique=True)
    await db.notifications.create_index("user_id")
    await db.notifications.create_index([("user_id", 1), ("read", 1), ("created_at", -1)])
    # Ruhezeit (#1206): nur zurückgehaltene Meldungen tragen das Feld - der Job ``quiet_digest`` sucht danach.
    await db.notifications.create_index("quiet_hold_until", sparse=True)
    # Sammel-Mail (#1662): je Person die gesammelten Mails, je Person und Zeitraum genau ein Lauf (services/mail_digest.py).
    await db.mail_digest_items.create_index("id", unique=True)
    await db.mail_digest_items.create_index([("user_id", 1), ("created_at", 1)])
    await db.mail_digest_items.create_index("digest_id", sparse=True)
    await db.mail_digest_items.create_index([("user_id", 1), ("dedupe_key", 1)], unique=True, name="user_dedupe",
                                            partialFilterExpression={"dedupe_key": {"$type": "string"}})
    await db.mail_digest_runs.create_index("id", unique=True)
    await db.mail_digest_runs.create_index([("user_id", 1), ("period", 1)], unique=True, name="user_period")
    await db.mail_digest_runs.create_index([("status", 1), ("claimed_at", 1)])
    # Erinnerung am Tag vorher (#1676): je Person und Termin ein Merker - gesucht nach Termin und Person, gelöscht mit dem Konto.
    # Nach dem Event braucht ihn niemand mehr: ``expires_at`` liegt 14 Tage nach Beginn.
    await db.event_day_before_sent.create_index([("key", 1), ("user_id", 1)])
    await db.event_day_before_sent.create_index("user_id")
    await db.event_day_before_sent.create_index("expires_at", expireAfterSeconds=0)
    await db.mobile_push_tokens.create_index("token", unique=True)
    # App-Releases (#250): ein Eintrag je Build.
    await db.app_releases.create_index("build", unique=True)
    await db.mobile_push_tokens.create_index([("user_id", 1), ("enabled", 1), ("updated_at", -1)])
    await db.mobile_push_tokens.create_index([("enabled", 1), ("last_ticket_status", 1), ("last_ticket_at", -1)])
    await db.mobile_push_tokens.create_index([("last_receipt_checked_at", -1)])
    # Ein Eintrag je Installation (#2467): beim neuen Token sucht die Anmeldung die alten Einträge derselben Installation.
    await db.mobile_push_tokens.create_index("installation_id", sparse=True)
    # Browser-Benachrichtigungen (#1163): eine Anmeldung je Browser, gefunden über den Hash der Adresse beim Push-Dienst.
    await db.web_push_subscriptions.create_index("endpoint_hash", unique=True)
    await db.web_push_subscriptions.create_index("id", unique=True)
    await db.web_push_subscriptions.create_index([("user_id", 1), ("updated_at", -1)])
    await db.web_push_subscriptions.create_index([("user_id", 1), ("session_family", 1)])
    await db.mobile_client_logs.create_index("id", unique=True)
    await db.mobile_client_logs.create_index("received_at")
    await db.mobile_client_logs.create_index([("status", 1), ("level", 1), ("received_at", -1)])
    await db.mobile_client_logs.create_index([("status", 1), ("priority_rank", 1), ("received_at", -1)])
    await db.mobile_client_logs.create_index([("user_id", 1), ("received_at", -1)])
    await db.mobile_client_logs.create_index([("user_id", 1), ("session_id", 1), ("fingerprint", 1), ("last_seen_at", -1)])
    await db.mobile_client_logs.create_index("expires_at", expireAfterSeconds=0)
    # Moderations-Protokoll (#2254): Discord-Maßnahmen je Konto für die Personen-Ansicht; nach zwei Jahren löscht MongoDB sie.
    await db.discord_moderation_log.create_index("id", unique=True)
    await db.discord_moderation_log.create_index([("user_id", 1), ("created_at", -1)])
    await db.discord_moderation_log.create_index("expires_at", expireAfterSeconds=0)
    # Discord-Aufrufe über Prozesse (#1803, services/discord_relay.py): der Leader holt den ältesten offenen Auftrag;
    # erledigte löscht MongoDB nach zehn Minuten.
    await db.discord_bot_calls.create_index([("status", 1), ("created_at", 1)])
    await db.discord_bot_calls.create_index("expires_at", expireAfterSeconds=0)
    # Discord-Vormerkungen aus anderen Prozessen (#1803, services/discord_marks.py); vergessene nach einem Tag weg.
    await db.discord_refresh_marks.create_index("expires_at", expireAfterSeconds=0)
    await db.direct_messages.create_index("id", unique=True)
    await db.direct_messages.create_index([("sender_id", 1), ("recipient_id", 1), ("created_at", -1)])
    await db.direct_messages.create_index([("recipient_id", 1), ("read_at", 1), ("created_at", -1)])
    # Alle Chats an einem Ort (#1148): „gelesen bis“ je Person und Unterhaltung.
    await db.chat_reads.create_index([("user_id", 1), ("key", 1)], unique=True)
    await db.friendships.create_index("id", unique=True)
    await db.friendships.create_index("pair_key", unique=True)
    await db.friendships.create_index([("requester_id", 1), ("status", 1), ("updated_at", -1)])
    await db.friendships.create_index([("recipient_id", 1), ("status", 1), ("updated_at", -1)])
    await db.user_blocks.create_index([("blocker_id", 1), ("blocked_id", 1)], unique=True)
    await db.user_blocks.create_index([("blocked_id", 1), ("created_at", -1)])
    await db.user_reports.create_index("id", unique=True)
    await db.user_reports.create_index([("status", 1), ("created_at", -1)])
    await db.user_reports.create_index([("target_user_id", 1), ("created_at", -1)])
    # Betriebssicht (#233): Fehlergruppen und langsame Anfragen, 30 Tage per TTL.
    await db.ops_errors.create_index("fingerprint", unique=True)
    await db.ops_errors.create_index([("resolved_at", 1), ("last_seen_at", -1)])
    await db.ops_errors.create_index("expires_at", expireAfterSeconds=0)
    await db.ops_slow_requests.create_index("at")
    await db.ops_slow_requests.create_index([("route", 1), ("at", -1)])
    await db.ops_slow_requests.create_index("expires_at", expireAfterSeconds=0)
    # Betrieb II (#265): Web Vitals 30 Tage, Check-Läufe 7 Tage, Alarm-Drosselung.
    await db.ops_vitals.create_index([("at", -1)])
    await db.ops_vitals.create_index("expires_at", expireAfterSeconds=0)
    await db.ops_check_runs.create_index([("at", -1)])
    await db.ops_check_runs.create_index("expires_at", expireAfterSeconds=0)
    await ensure_ops_check_indexes(db)
    await db.ops_alert_state.create_index("key", unique=True)
    # Audit
    await db.audit_logs.create_index("id", unique=True)
    await db.audit_logs.create_index("created_at")
    # Erfolge (#2337): Team-Beitritte und -Austritte je Person (wer war wann im Team) und die eigenen Ergebnismeldungen.
    await db.audit_logs.create_index([("action", 1), ("actor_id", 1)])
    # Cross-worker mutation leases.  These protect multi-document tournament
    # operations when multiple API workers receive the same action at once.
    await db.mutation_locks.create_index("resource", unique=True)
    await db.mutation_locks.create_index("expires_at", expireAfterSeconds=0)
    # Leader-Sperre (#1803, services/leader.py): wer Planer und Discord-Bot betreibt.
    await db.leader_leases.create_index("resource", unique=True)
    await db.leader_leases.create_index("expires_at", expireAfterSeconds=0)
    # Which competition write path actually runs.  Needed to decide - with
    # numbers instead of assumptions - when the classic store may be retired.
    await db.competition_write_usage.create_index([("created_at", -1)])
    await db.competition_write_usage.create_index([("engine", 1), ("capability", 1), ("created_at", -1)])
    await db.competition_write_usage.create_index("created_at", expireAfterSeconds=180 * 24 * 3600)
    # Auth helpers
    await db.password_reset_tokens.create_index("expires_at", expireAfterSeconds=0)
    await db.password_reset_tokens.create_index("token_hash")
    await db.password_reset_tokens.create_index([("user_id", 1), ("used", 1)])
    await db.email_verification_tokens.create_index("token_hash", unique=True)
    await db.email_verification_tokens.create_index("expires_at", expireAfterSeconds=0)
    await db.email_verification_tokens.create_index([("user_id", 1), ("used", 1)])
    await db.consent_records.create_index([("user_id", 1), ("recorded_at", -1)])
    await db.mfa_login_challenges.create_index("ticket_hash", unique=True)
    await db.mfa_login_challenges.create_index("expires_at", expireAfterSeconds=0)
    await db.passkeys.create_index("user_id")
    await db.passkey_challenges.create_index("expires_at", expireAfterSeconds=0)
    await db.passkey_challenges.create_index("user_id")
    # Plattform verknüpfen (#1027): ein Ablauf je Start, nach zehn Minuten räumt MongoDB ihn selbst weg.
    await db.platform_link_flows.create_index("flow_hash", unique=True)
    await db.platform_link_flows.create_index("expires_at", expireAfterSeconds=0)
    await db.platform_link_flows.create_index("user_id")
    await db.login_attempts.create_index("identifier")
    await db.login_attempts.create_index("created_at", expireAfterSeconds=3600)
    await db.rate_limits.create_index("key")
    await db.rate_limits.create_index("created_at", expireAfterSeconds=86400)
    await db.rate_limits.create_index("expires_at", expireAfterSeconds=0)
    # Spamschutz (#2067): Zähler je Stunde ohne Inhalt (90 Tage) und benutzte Formular-Token (bis kurz nach Ablauf).
    await db.spam_guard_stats.create_index("hour")
    await db.spam_guard_stats.create_index("expires_at", expireAfterSeconds=0)
    await db.spam_guard_tokens.create_index("expires_at", expireAfterSeconds=0)
    await db.access_links.create_index("id", unique=True)
    await db.access_links.create_index("token_hash", unique=True)
    await db.access_links.create_index([("target_type", 1), ("target_id", 1), ("is_active", 1)])
    await db.access_links.create_index("expires_at")
    # Begleitpersonen (#2615): die Links einer Anmeldung, und das verknüpfte Konto öffnet sein Event ohne Link.
    await db.access_links.create_index([("purpose", 1), ("registration_id", 1)])
    await db.access_links.create_index([("user_id", 1), ("target_type", 1), ("target_id", 1)])
    await db.refresh_tokens.create_index("id", unique=True)
    await db.refresh_tokens.create_index("jti", unique=True)
    await db.refresh_tokens.create_index("user_id")
    await db.refresh_tokens.create_index([("family_id", 1), ("revoked", 1)])
    await db.refresh_tokens.create_index("expires_at", expireAfterSeconds=0)
    await db.auth_sessions.create_index("family_id", unique=True)
    await db.auth_sessions.create_index("id", unique=True)
    await db.auth_sessions.create_index("user_id")
    await db.auth_sessions.create_index("expires_at", expireAfterSeconds=0)
    # Phase 2/3 collections
    await db.settings.create_index("id", unique=True)
    await db.schema_migrations.create_index("version", unique=True)
    await db.site_banners.create_index("id", unique=True)
    await db.site_banners.create_index([("enabled", 1), ("priority", -1), ("updated_at", -1)])
    await db.site_banner_stats.create_index("id", unique=True)
    await db.email_logs.create_index("created_at")
    await db.email_logs.create_index("contact_id", sparse=True)
    # Betrieb (#2447): „auffällig“ zählt fehlgeschlagene/übersprungene Sendungen in der Datenbank.
    await db.email_logs.create_index([("status", 1), ("created_at", -1)])
    await db.seasons.create_index("id", unique=True)
    await db.seasons.create_index("slug", unique=True)
    await db.seasons.create_index("slug_history")
    await db.tournament_groups.create_index("id", unique=True)
    await db.tournament_groups.create_index("tournament_id")
    # Zuständige je Liga (#2203, docs/LIGA.md Abschnitt 12)
    await db.league_staff.create_index("id", unique=True)
    await db.league_staff.create_index([("league_id", 1), ("user_id", 1)], unique=True)
    await db.league_staff.create_index("user_id")
    await db.tournament_staff_assignments.create_index("id", unique=True)
    await db.tournament_staff_assignments.create_index("tournament_id")
    await db.tournament_staff_assignments.create_index([("tournament_id", 1), ("user_id", 1), ("role", 1), ("scope", 1), ("scope_id", 1)])
    await db.tournament_staff_assignments.create_index("user_id")
    await db.tournament_stages.create_index("id", unique=True)
    await db.tournament_stages.create_index([("tournament_id", 1), ("number", 1)])
    await db.tournament_stages.create_index("creation_key", unique=True, sparse=True)
    # Turnier aus Vorlage (#1658): gespeicherte Vorlagen mit eindeutigem Namen.
    await db.tournament_templates.create_index("id", unique=True)
    await db.tournament_templates.create_index("name_key", unique=True)
    await db.matches_v2.create_index("id", unique=True)
    await db.matches_v2.create_index([("tournament_id", 1), ("stage_id", 1)])
    await db.matches_v2.create_index([("stage_id", 1), ("match_key", 1)])
    # Die Minuten-Jobs (#1940): Turniere mit wartender Auslosung bzw. offenen Spielen - gesucht von den Spielen her
    # (services/live_sweep). Der erste nur über die wenigen Spiele, die gerade auf ihr Los warten.
    await db.matches_v2.create_index([("tournament_id", 1)], name="draw_ready_pending",
                                     partialFilterExpression={"draw_ready": {"$type": "object"}})
    await db.matches_v2.create_index([("status", 1), ("tournament_id", 1)])
    await db.match_schedule_proposals.create_index("id", unique=True)
    await db.match_schedule_proposals.create_index([("match_id", 1), ("created_at", -1)])
    await db.match_chat_messages.create_index("id", unique=True)
    await db.match_chat_messages.create_index([("match_id", 1), ("created_at", -1)])
    await db.match_reports_v2.create_index("id", unique=True)
    await db.match_reports_v2.create_index("match_id")
    await db.tournament_chat_messages.create_index("id", unique=True)
    await db.tournament_chat_messages.create_index([("tournament_id", 1), ("created_at", -1)])
    # Membership / club system
    await db.memberships.create_index("user_id", unique=True)
    await db.memberships.create_index("member_number", unique=True, sparse=True)
    await db.memberships.create_index("member_status")
    await db.member_benefits.create_index("id", unique=True)
    await db.user_socials.create_index([("user_id", 1), ("platform", 1)], unique=True)
    # Gallery
    await db.gallery_albums.create_index("id", unique=True)
    await db.gallery_albums.create_index("slug", unique=True)
    await db.gallery_albums.create_index("slug_history")
    await db.gallery_albums.create_index("event_id")
    await db.gallery_photos.create_index("id", unique=True)
    await db.gallery_photos.create_index("album_id")
    await db.gallery_submissions.create_index("id", unique=True)
    await db.gallery_submissions.create_index([("album_id", 1), ("owner_id", 1)])
    await db.gallery_submissions.create_index("status")
    # Fotos vom Event (#1185, #1186): Quittung je Album und Person, Zähler je Person und Album - beide eindeutig.
    await ensure_event_photo_indexes(db)
    # News indexes for category / pinning
    await db.news_posts.create_index("category")
    await db.news_posts.create_index([("pinned", -1), ("created_at", -1)])
    # Events
    await db.events.create_index("event_type")
    await db.events.create_index("status")
    # Unter-Events (#2663): jede Event-Seite fragt, was an ihr hängt.
    await db.events.create_index("parent_event_id", sparse=True)
    # Documents
    await db.documents.create_index("id", unique=True)
    # Papierkram (#615): das erste Öffnen je Person und Dokument.
    await db.document_opens.create_index([("user_id", 1), ("doc_id", 1)], unique=True)
    # Übungsmodus für Helfer (#1685): genau ein Übungsturnier je Konto, auch wenn zwei Tabs es gleichzeitig anlegen.
    await db.practice_drills.create_index("user_id", unique=True)
    await db.documents.create_index("category")
    await db.documents.create_index([("pinned", -1), ("order_index", 1)])
    # Season points (Phase 7)
    await db.season_points.create_index("id", unique=True)
    await db.season_points.create_index("season_id")
    await db.season_points.create_index([("season_id", 1), ("user_id", 1)])
    await db.season_points.create_index([("season_id", 1), ("team_id", 1)])
    await db.season_points.create_index([("user_id", 1), ("source_type", 1), ("created_at", -1)])
    # Achievements v4 (Phase B Final) — replaces legacy badges/user_badges
    await db.achievement_groups.create_index("code", unique=True)
    await db.achievement_groups.create_index("category")
    await db.achievement_groups.create_index("is_negative")
    await db.achievements.create_index("code", unique=True)
    await db.achievements.create_index([("group_code", 1), ("level", 1)])
    await db.user_achievements.create_index([("user_id", 1), ("tier_code", 1)], unique=True)
    await db.user_achievements.create_index([("user_id", 1), ("earned_at", -1)])
    # Neuberechnung (#2340): Stand „schon still vergeben“ und Sammel-Nachricht lesen nur die nachgerechneten Stufen.
    await db.user_achievements.create_index("recount_id", sparse=True)
    # Phase 8: Mail queue
    await db.mail_jobs.create_index("id", unique=True)
    await db.mail_jobs.create_index([("status", 1), ("next_attempt_at", 1)])
    await db.mail_jobs.create_index([("status", 1), ("updated_at", 1)])
    # dedupe_key: eindeutig, nur für Zeilen mit Schlüssel - siehe AUDIT_UNIQUE_INDEXES (#2067).
    await db.mail_jobs.create_index("created_at")
    # Media ownership for user-facing media pickers
    await db.media_uploads.create_index("id", unique=True)
    await db.media_uploads.create_index("filename", unique=True)
    await db.media_uploads.create_index("owner_id")
    await db.media_uploads.create_index("media_scope")
    await db.media_uploads.create_index([("owner_id", 1), ("media_scope", 1)])
    await db.pending_file_cleanups.create_index("filename", unique=True)
    # Nacharbeit mit Grenze (#1046): der Aufräum-Job sucht die fälligen, Betrieb → Checks zählt nach Status.
    await db.pending_file_cleanups.create_index([("status", 1), ("next_attempt_at", 1)])
    await db.upload_events.create_index("id", unique=True)
    await db.upload_events.create_index("created_at")
    await db.upload_events.create_index([("status", 1), ("created_at", -1)])
    await db.upload_events.create_index([("media_scope", 1), ("created_at", -1)])
    await db.upload_events.create_index("expires_at", expireAfterSeconds=0)
    # Phase 9: Prize pickups
    await db.prize_pickups.create_index("id", unique=True)
    await db.prize_pickups.create_index("tournament_id")
    await db.prize_pickups.create_index("source_type")
    await db.prize_pickups.create_index("fastlap_challenge_id")
    await db.prize_pickups.create_index("user_id")
    await db.prize_pickups.create_index("team_id")
    await db.prize_pickups.create_index("status")
    await db.prize_pickups.create_index([("tournament_id", 1), ("place", 1), ("user_id", 1)])
    await db.prize_pickups.create_index([("tournament_id", 1), ("place", 1), ("team_id", 1)])
    # Phase D refinements
    await db.contact_messages.create_index("id", unique=True)
    await db.contact_messages.create_index([("status", 1), ("created_at", -1)])
    await db.contact_messages.create_index("user_id")
    # Ticket-Räume im Discord (#2252): einer je Anfrage.
    await db.discord_tickets.create_index("id", unique=True)
    await db.discord_tickets.create_index("contact_id", unique=True)
    await db.discord_tickets.create_index([("state", 1), ("delete_after", 1)])
    await db.discord_tickets.create_index("channel_id")
    await db.discord_tickets.create_index([("user_id", 1), ("state", 1)])
    await db.board_positions.create_index("id", unique=True)
    await db.board_positions.create_index("slug", unique=True)
    await db.board_positions.create_index("slug_history")
    await db.board_positions.create_index("order_index")
    await db.club_member_profiles.create_index("id", unique=True)
    await db.club_member_profiles.create_index("slug", unique=True)
    await db.club_member_profiles.create_index("slug_history")
    await db.club_member_profiles.create_index("gamertag")
    await db.club_member_profiles.create_index("order_index")
    # Erfolge sofort (#301): eine Person steht höchstens einmal in der Schlange.
    await db.achievement_eval_queue.create_index("user_id", unique=True)
    await db.achievement_eval_queue.create_index("due_at")
    await db.achievement_outbox.create_index([("user_id", 1), ("created_at", 1)])
    # Dolibarr (#316): ein Dokument je Konto und Installation; `member_key` trägt nur eine
    # bestätigte Zuordnung - zwei Konten können nie dasselbe Mitglied beanspruchen.
    await db.dolibarr_links.create_index([("user_id", 1), ("instance", 1)], unique=True)
    await db.dolibarr_links.create_index("member_key", unique=True, sparse=True)
    await db.dolibarr_links.create_index("status")
    await db.dolibarr_pending.create_index("key", unique=True)
    # Signierte Webhooks (#1540): jede Ereignis-Kennung einmal je Installation, nach sieben Tagen vergessen.
    await db.dolibarr_webhook_events.create_index("key", unique=True)
    await db.dolibarr_webhook_events.create_index("expires_at", expireAfterSeconds=0)
    # Teilnahmen in der Akte (#847): eine Meldung je Kennung und Installation; der Abgleich liest nach Tag.
    await db.dolibarr_participations.create_index("key", unique=True)
    await db.dolibarr_participations.create_index([("instance", 1), ("day", 1)])
    # Rechnungsaufträge (#317): je Buchung höchstens ein offener Auftrag.
    await db.billing_orders.create_index("id", unique=True)
    await db.billing_orders.create_index([("kind", 1), ("registration_id", 1), ("status", 1)])
    await db.billing_orders.create_index([("status", 1), ("created_at", 1)])
    # Geschäftspartner von Nicht-Mitgliedern je Installation (#316)
    await db.billing_customers.create_index([("user_id", 1), ("instance", 1)], unique=True)
    # Prüfcodes der Mitgliedskarte (#346): fünf Minuten, dann weg.
    await db.member_card_tokens.create_index("token", unique=True)
    await db.member_card_tokens.create_index("expires_at", expireAfterSeconds=0)
    # Mitgliedskarte in Google Wallet (#2692): je Konto höchstens ein Pass.
    await db.google_wallet_passes.create_index("user_id", unique=True)
    # Persönlicher Kalender-Link (#1189): je Konto einer, gefunden über den Hash des Tokens.
    await db.calendar_feed_tokens.create_index("user_id", unique=True)
    await db.calendar_feed_tokens.create_index("token_hash", unique=True)
    # Einlass bei der Generalversammlung (#845): je Versammlung und Mitglied ein Stand, die letzten Zahlen je Versammlung.
    await db.meeting_admissions.create_index([("meeting_id", 1), ("member_id", 1)], unique=True)
    # Erfolg „Erste/r im Saal“ (#2691): je Versammlung höchstens ein Einlass mit dem Merker ``first`` - auch bei zwei
    # Scans zugleich (services/dolibarr_admission.claim_first).
    await db.meeting_admissions.create_index("meeting_id", name="meeting_first_unique", unique=True,
                                             partialFilterExpression={"first": True})
    await db.meeting_admission_counts.create_index("meeting_id", unique=True)
    # Letzter verlässlicher Stand der eigenen Rechnungen (#296) - für den Ausfall, nie für PDFs.
    await db.dolibarr_invoice_cache.create_index("user_id", unique=True)
    await db.dolibarr_invoice_cache.create_index("expires_at", expireAfterSeconds=0)
    # Ehrungen fürs öffentliche Profil (#848): ein Zwischenstand je Konto.
    await db.dolibarr_honours.create_index("user_id", unique=True)
    await db.dolibarr_pending.create_index("due_at")
    await db.live_streams.create_index("user_id", unique=True)
    await db.live_streams.create_index("twitch_login")
    await db.twitch_stream_sessions.create_index("stream_id", unique=True)
    await db.twitch_stream_sessions.create_index([("user_id", 1), ("started_at", -1)])
    await db.twitch_stream_sessions.create_index("is_live")
    # Adventkalender (#641): ein Türchen je Jahr und Tag; eine Person öffnet jedes höchstens einmal.
    await db.advent_doors.create_index([("year", 1), ("day", 1)], unique=True)
    await db.advent_openings.create_index([("user_id", 1), ("year", 1), ("day", 1)], unique=True)
    await db.advent_openings.create_index([("year", 1), ("day", 1)])
    await db.advent_views.create_index([("year", 1), ("day", 1)], unique=True)
    # Geschenkte Saison-Sticker (#736): der Nikolaus bringt jeder Person einen je Jahr.
    await db.user_stickers.create_index([("user_id", 1), ("source", 1), ("year", 1)], unique=True)
    # Ostereiersuche (#646): ein Jahr je Suche, jedes Ei einmal je Jahr, jede Person findet jedes Ei einmal.
    await db.easter_hunts.create_index("year", unique=True)
    await db.easter_eggs.create_index([("year", 1), ("egg_no", 1)], unique=True)
    await db.easter_eggs.create_index([("hunt_id", 1), ("route", 1), ("channel", 1)])
    await db.easter_finds.create_index([("hunt_id", 1), ("user_id", 1), ("egg_no", 1)], unique=True)
    await db.easter_finds.create_index("user_id")
    await db.easter_progress.create_index([("hunt_id", 1), ("user_id", 1)], unique=True)
    await db.easter_progress.create_index([("hunt_id", 1), ("completed_at", 1)])
    await db.easter_progress.create_index("user_id")
    # Saison-Gewinne (#641): eine Verlosung je Quelle, eine Teilnahme je Person.
    await db.season_raffles.create_index("id", unique=True)
    await db.season_raffles.create_index("source_key", unique=True)
    await db.season_raffle_entries.create_index([("raffle_id", 1), ("user_id", 1)], unique=True)
    await db.season_raffle_entries.create_index("user_id")
    # Liga Stufe 1 – Rahmen (A) (docs/LIGA.md): Liga → Season → Liga N; die Staffel ist ein Turnier mit league_context.
    await db.leagues.create_index("id", unique=True)
    await unique_index(db.leagues, "slug", "league_slug")
    await db.leagues.create_index("game_id")
    await db.league_seasons.create_index("id", unique=True)
    await unique_index(db.league_seasons, [("league_id", 1), ("number", 1)], "league_season_number")
    await unique_index(db.league_seasons, [("league_id", 1), ("slug", 1)], "league_season_slug")
    await db.league_seasons.create_index("status")
    await db.league_divisions.create_index("id", unique=True)
    await unique_index(db.league_divisions, [("season_id", 1), ("level", 1)], "league_division_level")
    await db.tournaments.create_index("league_context.season_id", name="league_context_season",
                                      partialFilterExpression={"league_context": {"$type": "object"}})
    await unique_index(db.tournaments, [("league_context.division_id", 1), ("league_context.staffel", 1)],
                       "league_staffel", partialFilterExpression={"league_context": {"$type": "object"}})
    # Saisonabschluss (F.1, #1645): eine Zeile je Fassung des Endstands einer Staffel; höchstens eine gilt (``active``).
    await db.league_final_tables.create_index("id", unique=True)
    await db.league_final_tables.create_index([("tournament_id", 1), ("version", 1)], unique=True, name="league_final_version")
    await db.league_final_tables.create_index(
        "tournament_id", unique=True, name="league_final_active", partialFilterExpression={"active": True})
    await db.league_final_tables.create_index("season_id")
    # Season-Historie an Team und Spieler (F.2, #1627): nur geltende Fassungen.
    await db.league_final_tables.create_index("team_ids", name="league_final_teams", partialFilterExpression={"active": True})
    await db.league_final_tables.create_index("player_ids", name="league_final_players", partialFilterExpression={"active": True})
    # Gesamtwertung über Seasons (F.5, #2215): eine Zeile je Fassung je Zeitraum und Liga N; höchstens eine gilt - auch wenn zwei zugleich
    # abschließen.
    await db.league_overall_finals.create_index("id", unique=True)
    await db.league_overall_finals.create_index([("period_id", 1), ("level", 1), ("version", 1)], unique=True, name="league_overall_version")
    await db.league_overall_finals.create_index([("period_id", 1), ("level", 1)], unique=True, name="league_overall_active",
                                                partialFilterExpression={"active": True})
    await db.league_overall_finals.create_index("league_id")
    # Neue Season aus dem Vorgänger (F.2): höchstens eine je Vorgänger - auch bei einem Doppelklick.
    await unique_index(db.league_seasons, "predecessor_id", "league_season_predecessor",
                       partialFilterExpression={"predecessor_id": {"$type": "string"}})
    # Liga im Discord (#1642): je Spieltag bzw. Saisonende höchstens eine Meldung - der Job belegt den Schlüssel vor dem Senden.
    await unique_index(db.league_discord_posts, "dedupe_key", "league_discord_dedupe")
    await db.league_discord_posts.create_index("season_id")
    # Matchräume im Discord (#1672): ein Eintrag je Spiel - nie zwei Räume.
    await unique_index(db.discord_match_rooms, "match_id", "discord_match_rooms_match")
    await db.discord_match_rooms.create_index([("state", 1), ("delete_at", 1)])
    await db.discord_match_rooms.create_index("tournament_id")
    await init_audit_indexes(db)


async def unique_index(collection, keys, name: str, **options) -> bool:
    """Eindeutiger Index, der den Start nicht gefährdet (#930). Liegen in der Sammlung schon Dubletten, scheitert der
    Aufbau - dann bleibt ein gewöhnlicher Index und eine Warnung im Log, der Server startet trotzdem. Sind die
    Dubletten bereinigt, greift der eindeutige beim nächsten Start von selbst (der gewöhnliche macht ihm vorher Platz:
    zwei Indizes auf denselben Feldern lässt MongoDB nicht zu).

    Sichtbar ist das nicht nur im Log (#1043): Betrieb → Checks zeigt jeden fehlenden eindeutigen Index
    (``blocked_unique_indexes``). Bereinigt wird nie hier, sondern mit ``scripts/unique_index_duplicates.py``."""
    unique, plain = f"{name}_unique", f"{name}_plain"
    existing = await collection.index_information()
    if unique in existing:
        return True
    if plain in existing:
        await collection.drop_index(plain)
    try:
        await collection.create_index(keys, unique=True, name=unique, **options)
        return True
    except OperationFailure as exc:
        # Ohne den Text der Datenbank: der nennt den doppelten Schlüssel, und der kann eine Kennung der Person sein.
        logger.warning("[indexes] %s: Dubletten verhindern den eindeutigen Index %s - gewöhnlicher Index angelegt "
                       "(Fehlercode %s; Betrieb → Checks, scripts/unique_index_duplicates.py)",
                       collection.name, unique, getattr(exc, "code", None))
        await collection.create_index(keys, name=plain, **options)
        return False


FASTLAP_PRIZE_KEY = [("source_type", 1), ("fastlap_challenge_id", 1), ("fastlap_source_key", 1), ("place", 1), ("user_id", 1)]
# Gewöhnliche Indizes, die ein eindeutiger aus der Vollprüfung ersetzt (gleiche Felder) - beim Start weg damit.
REPLACED_INDEXES = (
    ("prize_pickups", "_".join(f"{field}_{direction}" for field, direction in FASTLAP_PRIZE_KEY)),
    # Der frühere gewöhnliche Index auf dedupe_key - jetzt eindeutig (#2067).
    ("mail_jobs", "dedupe_key_1"),
)

# Vollprüfung Oktober 2026 (#930): diese Sammlungen werden bei fast jeder Anfrage gelesen und hatten keinen Index;
# „einmal je …“ war bisher nur im Code geprüft, zwei gleichzeitige Anfragen konnten zwei Zeilen anlegen.
AUDIT_UNIQUE_INDEXES: tuple[tuple[str, Any, str, dict], ...] = (
    ("user_xp", "user_id", "user", {}),
    # Zeremonie einmal je Konto (#2450): je Person eine Zeile - bei jedem Seitenaufruf gelesen.
    ("ceremony_seen", "user_id", "user", {}),
    # Stand der Zähler und Signale der Erfolge: je Konto eine Zeile bzw. eine je Signal - bei jeder Auswertung und
    # seit #615 bei jedem Abruf der Abstimmungen gelesen.
    ("user_achievement_stats", "user_id", "user", {}),
    ("user_signals", [("user_id", 1), ("name", 1)], "user_name", {}),
    ("news_reads", [("user_id", 1), ("news_id", 1)], "user_news", {}),
    ("discord_memberships", [("user_id", 1), ("guild_id", 1)], "user_guild", {}),
    ("youtube_videos", [("channel_id", 1), ("video_id", 1)], "channel_video", {}),
    # Ein fremdes Konto gehört zu höchstens einem Nutzer. Verknüpfungen ohne Kennung der Plattform bleiben außen vor.
    ("platform_links", [("platform", 1), ("external_id", 1)], "platform_external",
     {"partialFilterExpression": {"external_id": {"$type": "string"}}}),
    # Je Person und Plattform eine Verknüpfung (#1027) - link_account legt sie in einem Schritt an.
    ("platform_links", [("user_id", 1), ("platform", 1)], "user_platform", {}),
    # Discord (#631): je Person und Tag bzw. je Server und Tag genau eine Zeile - der Bot zählt bei jeder Nachricht hoch.
    ("discord_activity", [("user_id", 1), ("day", 1)], "user_day", {}),
    ("discord_guild_stats", [("guild_id", 1), ("day", 1)], "guild_day", {}),
    ("discord_guild_active", [("guild_id", 1), ("day", 1), ("user_id", 1)], "guild_day_user", {}),
    # Aufstiegs-Meldung (#2238): je Person, Prestige-Stufe und Löwenrang höchstens eine Meldung.
    ("discord_rank_ups", "key", "key", {}),
    # Je eingefrorenem Preis höchstens ein Rechnungsauftrag (#1184). Nur Aufträge mit Schlüssel zählen - ältere haben
    # keinen und können den Aufbau nie blockieren; Dubletten ließen ohnehin nur einen gewöhnlichen Index zurück.
    ("billing_orders", "booking_key", "booking_key", {"partialFilterExpression": {"booking_key": {"$exists": True}}}),
    # Mail-Warteschlange (#2067): je Schlüssel gegen doppelten Versand höchstens eine Mail - Grundlage für das
    # Einreihen per Upsert (services/mail_outbox.py). Mails ohne Schlüssel (dedupe_key fehlt oder null) zählen nicht.
    ("mail_jobs", "dedupe_key", "dedupe_key", {"partialFilterExpression": {"dedupe_key": {"$type": "string"}}}),
    # Je Konto, Mitglied, Zweck, Entscheidung und Fassung höchstens ein offener Einwilligungsauftrag (#1537): zwei
    # gleichzeitige Klicks schicken dieselbe Kennung an Dolibarr. Abgeschlossene Aufträge bleiben außen vor.
    ("consent_decisions", [("user_id", 1), ("member_id", 1), ("code", 1), ("decision", 1), ("version", 1)], "open_decision",
     {"partialFilterExpression": {"status": {"$in": ["sent", "pending"]}}}),
    # Fast Lap (#1584): je Platz, Quelle und Person ein Gewinn, je Saison, Strecke und Person eine Punktezeile - der
    # Abgleich nach einer Korrektur schreibt per Upsert darauf.
    ("prize_pickups", FASTLAP_PRIZE_KEY, "fastlap_place_user", {"partialFilterExpression": {"source_type": "fastlap"}}),
    # Belohnungen der Liga (F.4, #2214): je Belohnung und Anmeldung einer Staffel ein Eintrag bzw. ein echter Gewinn - auch wenn zwei
    # Abschlüsse zugleich schreiben. Der Meister-Eintrag und Turnier-Auszeichnungen haben keinen ``reward_key`` und zählen nicht.
    ("tournament_awards", [("tournament_id", 1), ("reward_key", 1)], "tournament_award_reward",
     {"partialFilterExpression": {"reward_key": {"$type": "string"}}}),
    ("prize_pickups", [("tournament_id", 1), ("reward_key", 1)], "league_reward",
     {"partialFilterExpression": {"source_type": "league_reward"}}),
    # Saisonende-Moment (#1639): je Season und Co-Team (bzw. Person einer Einzel-Liga) genau ein Eintrag - auch wenn zwei Abgleiche
    # zugleich anlegen (services/league_moments.py).
    ("league_moments", "key", "season_entrant", {}),
    ("season_points", [("season_id", 1), ("source_type", 1), ("source_id", 1), ("user_id", 1)], "fastlap_source_user",
     {"partialFilterExpression": {"source_type": "fastlap"}}),
    # Shop (#1703, docs/SHOP.md): je Idempotenzschlüssel eine Bestellung, je Bestellung ein Printful-Auftrag, jedes
    # einmalige Ereignis einmal je Bestellung, jede Position einmal; Katalog mit eindeutigen Schlüsseln. Anlegen,
    # Trockenlauf und Rückweg: services/shop_schema.py (Migration 13).
    # Vereins-T-Shirt beim Erstbeitritt (#2963): ein Eintrag je Konto und je Mitglied - nie ein zweites Shirt.
    ("club_shirts", "user_id", "club_shirt_user", {}),
    ("club_shirts", "member_key", "club_shirt_member", {"partialFilterExpression": {"member_key": {"$type": "string"}}}),
    ("shop_orders", "idempotency_key", "idempotency_key", {}),
    ("shop_orders", "printful_external_id", "printful_external_id", {}),
    ("shop_order_items", [("order_id", 1), ("position", 1)], "order_position", {}),
    ("shop_order_events", [("order_id", 1), ("event_key", 1)], "order_event", {}),
    ("shop_products", "slug", "slug", {}),
    ("shop_variants", "sku", "sku", {}),
    ("shop_designs", [("design_key", 1), ("version", 1)], "design_version", {}),
    # Druckdateien (#1708): der öffentliche Zufallsschlüssel je Version (ältere Zeilen ohne Schlüssel: sparse).
    ("shop_designs", "public_id", "public_id", {"sparse": True}),
    ("shop_design_profiles", "design_key", "design_key", {}),
    # Gamertag-Druckdateien (#1711): je Prüfsumme eine Testdatei (nur Testdateien werden geteilt - Bestelldateien
    # bekommen je Bestellung eine eigene Zeile), je Zeile ein eigener Zufallsschlüssel für die öffentliche Adresse.
    ("shop_gamertag_files", [("purpose", 1), ("sha256", 1)], "test_sha256",
     {"partialFilterExpression": {"purpose": "test"}}),
    ("shop_gamertag_files", "public_id", "public_id", {}),
    # Je Platzierung gehört eine Shirtfarbe zu höchstens einem Design - atomar über diesen Index (#1708).
    ("shop_design_colors", [("placement", 1), ("color_key", 1)], "placement_color", {}),
    ("shop_printful_variants", [("provider", 1), ("variant_id", 1)], "provider_variant", {}),
    ("shop_carts", "user_id", "user", {}),
    # Printful-Adapter (#1705): je external_id ein Claim vor dem Anlegen eines Entwurfs, je Auftrag und je
    # Idempotenzschlüssel ein Claim vor dem Bestätigen - nur wer den Insert gewinnt, sendet.
    ("shop_printful_drafts", "external_id", "external_id", {}),
    ("shop_printful_confirmations", "order_id", "order", {}),
    ("shop_printful_confirmations", "idempotency_key", "idempotency_key", {}),
    # Druckvorlagen und Druckdateien (#2069): je Printful-Produkt eine Vorlage; je Druckdatei ein eigener
    # Zufallsschlüssel; je Produkt, Fläche, Gruppe und Farbe zählt die Version der Grunddatei eindeutig hoch.
    ("shop_print_templates", "printful_product_id", "printful_product", {}),
    ("shop_print_files", "public_id", "public_id", {}),
    ("shop_print_files", [("product_id", 1), ("placement", 1), ("group", 1), ("color_key", 1), ("version", 1)],
     "base_version", {"partialFilterExpression": {"purpose": "base"}}),
    # Testentwürfe an Printful (#2062): je Kennung und je external_id genau ein Protokoll.
    ("shop_test_drafts", "id", "id", {}),
    # Nachweise zu Spielen (#2360): je Abruf eines Bildes nach ``id``, der Aufräum-Job blättert aufsteigend danach. Die
    # Kennung kommt an beiden Schreibstellen aus ``models.new_id`` (uuid4) - Dubletten im Altbestand sind nicht zu erwarten;
    # gäbe es doch eine, bleibt der Start heil und der Index steht unter Betrieb → Checks als fehlend.
    ("match_proof_photos", "id", "id", {}),
    ("shop_test_drafts", "external_id", "external_id", {}),
    # Mockups (#1710): je Produkt und Farbe höchstens ein offener Auftrag - ``active_key`` steht nur, solange er läuft.
    ("shop_mockup_jobs", "active_key", "active_key", {"partialFilterExpression": {"active_key": {"$type": "string"}}}),
    # Liga-Erinnerungen (#1647): je Person und Schlüssel eine Nachricht - ein doppelter Joblauf legt keine zweite an
    # (services/user_notifications.py). Nur Zeilen mit ``unique_dedupe_key`` zählen, also nur die Liga-Arten.
    ("notifications", [("user_id", 1), ("unique_dedupe_key", 1)], "user_unique_dedupe",
     {"partialFilterExpression": {"unique_dedupe_key": {"$type": "string"}}}),
)
AUDIT_INDEXES: tuple[tuple[str, Any], ...] = (
    # Protokoll der Season im Leitstand (E.4, #2209): je Season bzw. Staffel, neueste zuerst (``league_desk.log_query``).
    ("audit_logs", [("target_id", 1), ("created_at", -1)]),
    ("audit_logs", [("data.season_id", 1), ("created_at", -1)]),
    ("platform_links", "user_id"),
    # Jahreswertung (#2123): je Turnier alle Einträge beim (erneuten) Veröffentlichen und in Migration 18.
    ("season_points", [("source_id", 1), ("source_type", 1)]),
    ("moderation_sanctions", [("user_id", 1), ("status", 1)]),  # bei jeder Chat-Nachricht gelesen
    ("moderation_strikes", "user_id"),
    # Frist nach der Kontolöschung (#1029): der tägliche Job sucht danach.
    ("consent_records", "erase_after"),
    ("consent_decisions", "erase_after"),
    ("moderation_strikes", "erase_after"),
    ("moderation_sanctions", "erase_after"),
    ("user_reports", "erase_after"),
    ("match_reports_v2", "erase_after"),
    ("contact_messages", "erase_after"),
    ("moderation_strikes", [("source", 1), ("ref_id", 1)]),
    ("team_members", [("team_id", 1), ("user_id", 1)]),
    ("team_members", "user_id"),
    ("membership_applications", [("user_id", 1), ("status", 1)]),
    ("membership_applications", "status"),
    ("media_scans", "state"),
    ("media_scans", "owner_id"),
    ("billing_cases", [("order_id", 1), ("status", 1)]),
    ("billing_cases", "status"),
    ("tournament_awards", [("tournament_id", 1), ("registration_id", 1)]),
    ("tournament_awards", "registration_id"),
    # Zeremonie der Belohnungen (F.4): „was habe ich noch nicht gesehen“ je Person.
    ("tournament_awards", "audience_ids"),
    # Saisonende-Moment (#1639): „was habe ich noch nicht gesehen“ je Person, Abgleich je Season, Hinweis an Profil und Teamseite.
    ("league_moments", "audience_ids"),
    ("league_moments", "season_id"),
    ("league_moments", "player_ids"),
    ("league_moments", "team_id"),
    ("team_squads", "team_id"),
    ("chat_attachments", "owner_id"),
    ("chat_attachments", [("status", 1), ("created_at", 1)]),
    # Nachweise zu Spielen (#2360): je Liste nach ``match_id``. Der eindeutige Index nach ``id`` steht oben.
    ("match_proof_photos", "match_id"),
    ("stream_watches", [("user_id", 1), ("day", 1), ("key", 1)]),
    ("match_commendations", [("match_id", 1), ("from_registration_id", 1)]),
    ("match_commendations", "to_registration_id"),
    ("match_commendations", "from_user_id"),
    ("club_member_profiles", "user_id"),
    ("club_member_profiles", "dolibarr_member_id"),
    # Felder, nach denen Startseite und Listen filtern oder sortieren.
    ("news_posts", [("published", 1), ("published_at", -1)]),
    ("seasons", "status"),
    ("tournaments", "start_date"),
    ("events", "start_date"),
    ("f1_challenges", "start_date"),
    # Statistik je Server (#631): Auskunft und Löschen je Konto, Aufräumen und Fenster je Tag.
    ("discord_guild_active", "user_id"),
    ("discord_guild_active", "day"),
    # Shop (#1703): Kennungen statt Schlüssel - Bestellungen je Konto und nach Stand, Positionen und Ereignisse je
    # Bestellung, Varianten je Produkt.
    ("club_shirts", "id"),
    ("club_shirts", [("status", 1), ("updated_at", 1)]),
    ("shop_orders", "id"),
    ("shop_orders", "user_id"),
    ("shop_gamertag_files", "user_id"),  # Kontolöschung und Auskunft (#1711)
    ("shop_print_files", "user_id"),  # Bestelldateien mit Gamertag: Kontolöschung und Auskunft (#2069)
    ("shop_print_files", "order_id"),
    ("shop_orders", [("status", 1), ("created_at", -1)]),
    ("shop_order_items", "user_id"),
    ("shop_order_events", [("order_id", 1), ("at", 1)]),
    # Benachrichtigungen (#1722): der Job liest neue Ereignisse nach Art und Zeit.
    ("shop_order_events", [("kind", 1), ("at", 1)]),
    ("shop_products", "id"),
    ("shop_variants", "id"),
    ("shop_variants", "product_id"),
    # Mockups (#1710): die Warteschlange nach Stand und Zeit, Aufträge und Bilder je Produkt.
    ("shop_mockup_jobs", [("state", 1), ("next_attempt_at", 1)]),
    ("shop_mockup_jobs", "product_id"),
    ("shop_buyer_mockups", [("state", 1), ("next_attempt_at", 1)]),
    ("shop_buyer_mockups", [("user_id", 1), ("key", 1), ("created_at", -1)]),
    ("shop_buyer_mockups", "order_id"),
    ("shop_product_images", [("product_id", 1), ("superseded_at", 1)]),
    # Frühere Fassungen eines Produkts (#1707), die neueste zuerst.
    ("shop_product_versions", [("product_id", 1), ("replaced_at", -1)]),
    # Erfolge (#2338): Chat-Zähler je Person und Tag, besuchte Events je Person.
    ("team_chat_messages", [("user_id", 1), ("created_at", 1)]),
    ("match_chat_messages", [("user_id", 1), ("created_at", 1)]),
    ("tournament_chat_messages", [("user_id", 1), ("created_at", 1)]),
    ("event_registrations", "user_id"),
    # Kapitän im Altbestand (#2338): die letzte Übergabe je Team aus dem Protokoll (achievement_counters._last_handover).
    ("audit_logs", [("action", 1), ("target_id", 1), ("created_at", -1)]),
)


async def merge_duplicate_platform_links(db) -> int:
    """Vor dem eindeutigen Index user_platform (#1027): Gibt es für eine Person und Plattform mehrere Zeilen, bleibt
    die zuletzt verknüpfte - sie ist die, die das Profilfeld zuletzt gefüllt hat. Läuft nur, solange der eindeutige
    Index fehlt; danach kann keine Dublette mehr entstehen."""
    if "user_platform_unique" in await db.platform_links.index_information():
        return 0
    groups = await db.platform_links.aggregate([
        {"$group": {"_id": {"user_id": "$user_id", "platform": "$platform"}, "count": {"$sum": 1}}},
        {"$match": {"count": {"$gt": 1}}},
    ]).to_list(None)
    removed = 0
    for group in groups:
        rows = await db.platform_links.find(dict(group["_id"]), {"_id": 1}).sort([("linked_at", -1), ("_id", -1)]).to_list(None)
        stale = [row["_id"] for row in rows[1:]]
        if stale:
            removed += (await db.platform_links.delete_many({"_id": {"$in": stale}})).deleted_count
    if removed:
        logger.warning("[indexes] platform_links: %s doppelte Verknüpfungen zusammengeführt", removed)
    return removed


async def blocked_unique_indexes(db) -> list[str]:
    """Welche eindeutigen Indizes aus der Vollprüfung noch fehlen - für Betrieb → Checks (#1043). Gelesen wird der Stand
    in der Datenbank, nicht der des letzten Starts: nach einer Bereinigung samt Index ist die Prüfung gleich grün."""
    blocked = []
    for collection, _keys, name, _options in AUDIT_UNIQUE_INDEXES:
        if f"{name}_unique" not in await getattr(db, collection).index_information():
            blocked.append(f"{collection}.{name}")
    return blocked


async def init_audit_indexes(db) -> dict:
    """Die Indizes aus der Vollprüfung. Gibt zurück, welche eindeutigen an Dubletten gescheitert sind."""
    await merge_duplicate_platform_links(db)
    for collection, name in REPLACED_INDEXES:
        if name in await getattr(db, collection).index_information():
            await getattr(db, collection).drop_index(name)
    blocked = []
    for collection, keys, name, options in AUDIT_UNIQUE_INDEXES:
        if not await unique_index(getattr(db, collection), keys, name, **options):
            blocked.append(f"{collection}.{name}")
    for collection, keys in AUDIT_INDEXES:
        await getattr(db, collection).create_index(keys)
    return {"unique": len(AUDIT_UNIQUE_INDEXES) - len(blocked), "blocked": blocked, "plain": len(AUDIT_INDEXES)}


async def close_client():
    global _client
    if _client is not None:
        _client.close()
        _client = None
