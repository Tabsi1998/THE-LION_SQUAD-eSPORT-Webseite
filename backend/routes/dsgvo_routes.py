"""GDPR endpoints: data export and account anonymisation."""

import json
from datetime import date, datetime

from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import StreamingResponse

from database import get_db
from auth import require_super, get_current_user
from services import (account_erasure, duty_requests, duty_roster, duty_shift_wishes, event_companions, event_polls, event_tally, league_applications,
                      league_schedule, league_season_cancel, league_staffel_restore, match_flow, discord_modlog)
from services.competition_privacy import league_appearance_snapshot, registration_match_snapshot
from models import now_utc, new_id

dsgvo_router = APIRouter(prefix="/api/dsgvo", tags=["dsgvo"])

# Auskunft (#1030). Welche Sammlung wo steht, legt services/personal_data.py fest; ein Test vergleicht beide Listen.
# Nie in die Auskunft: Prüfwerte, Schlüssel und Speicherorte - sie sagen über die Person nichts aus und wären außerhalb
# des Systems ein Werkzeug.
HIDDEN_KEYS = frozenset({"_id", "password_hash", "password_contract", "token_hash", "storage_key", "poster_key", "mfa_secret", "mfa_pending_secret",
                         "mfa_recovery_code_hashes", "mfa_totp_last_counter"})
# Seitenweise lesen statt einer Obergrenze: jede Liste kommt vollständig, sortiert nach dem Zeitpunkt des Anlegens (_id).
EXPORT_PAGE = 500
# Meldungen über die Person: Art und Stand - wer gemeldet hat und was er schrieb, bleibt bei ihm (Art. 15 Abs. 4).
REPORT_ABOUT_ME = ("id", "category", "status", "created_at", "reviewed_at")
# Einträge im Adminprotokoll, in denen die Person gehandelt hat: nur der Vorgang - der Inhalt betrifft andere.
AUDIT_FIELDS = ("id", "action", "target_type", "created_at")
# Nachrichten: eigene mit Inhalt; empfangene nur als Vorgang (wann, in welchem Gespräch, gelesen) - der Inhalt ist der der
# anderen Person. Gruppen-Chats (Team, Match, Turnier) nennen nur die eigenen Nachrichten.
OWN_MESSAGE = ("id", "message", "sticker", "type", "created_at", "updated_at", "deleted_at", "read_at")
RECEIVED_MESSAGE = ("id", "created_at", "read_at")
CHAT_PLACE = ("team_id", "match_id", "stage_id", "tournament_id")
# Terminvorschläge: der eigene Vorschlag - wer auf der anderen Seite entschieden hat und was er dazu schrieb, nicht.
PROPOSAL = ("id", "match_id", "match_collection", "tournament_id", "stage_id", "kind", "status", "scheduled_at", "note",
            "parent_proposal_id", "created_at", "updated_at")
# Dateien: was die Datei ist und wie sie geprüft wurde - ohne Dateinamen, Adresse oder Ablageort.
UPLOAD = ("id", "media_scope", "media_type", "kind", "mime", "size", "width", "height", "scan_state", "status", "created_at",
          "updated_at")
UPLOAD_EVENT = ("id", "created_at", "endpoint", "media_scope", "kind", "mime", "size", "status", "status_code", "duration_ms",
                "ip", "user_agent")
ATTACHMENT = ("id", "kind", "mime", "size", "width", "height", "status", "context", "created_at", "updated_at")
# Nachweise (#2360): ``type`` und ``link`` (Video-Link) und der Bezug (``context``) gehören zur Auskunft.
PROOF_PHOTO = ("id", "match_id", "tournament_id", "registration_id", "type", "link", "context", "mime", "size", "width", "height",
               "status", "created_at", "updated_at")


# Betrieb (#2447): Kennung der Person, die einen Eintrag quittiert bzw. gelöst hat - nicht die der Auskunft.
OPS_ACTOR_FIELDS = ("acknowledged_by", "resolved_by")


def _clean(row: dict, *drop: str) -> dict:
    return {key: value for key, value in row.items() if key not in HIDDEN_KEYS and key not in drop}


def _pick(*keys: str):
    return lambda row: {key: row.get(key) for key in keys}


def _audit_entry(user_id: str):
    def shape(row: dict) -> dict:
        entry = {key: row.get(key) for key in AUDIT_FIELDS}
        if row.get("target_id") == user_id:
            entry["data"] = row.get("data")
        return entry
    return shape


def _report(user_id: str):
    def shape(row: dict) -> dict:
        if row.get("reporter_id") == user_id:
            return _clean(row, "reviewed_by")
        return {**{key: row.get(key) for key in REPORT_ABOUT_ME}, "about_me": True}
    return shape


def _direct_message(user_id: str):
    def shape(row: dict) -> dict:
        if row.get("sender_id") == user_id:
            return {**{key: row.get(key) for key in OWN_MESSAGE}, "conversation": row.get("recipient_id"),
                    "attachments": len(row.get("attachments") or [])}
        return {**{key: row.get(key) for key in RECEIVED_MESSAGE}, "conversation": row.get("sender_id"), "received": True}
    return shape


def _sanction(row: dict) -> dict:
    out = _clean(row, "created_by", "lifted_by")
    if isinstance(out.get("appeal"), dict):
        out["appeal"] = {key: value for key, value in out["appeal"].items() if key != "decided_by"}
    return out


def _league_sanction(row: dict) -> dict:
    """Strafe der Liga (E.3): ohne die Kennungen der Leitung."""
    out = _clean(row, "created_by", "final_by", "revoked_by", "conflict_reason", "effect", "proof_ids")
    if isinstance(out.get("appeal"), dict):
        out["appeal"] = {key: value for key, value in out["appeal"].items() if key != "decided_by"}
    return out


def team_appeal_query(user_id: str) -> dict:
    """Einsprüche, die die Person gegen die Strafe eines Co-Teams eingelegt hat (E.3) - die Strafe selbst gehört dem Co-Team."""
    return {"appeal.by": user_id, "user_id": {"$ne": user_id}}


def _team_appeal(row: dict) -> dict:
    """Nur der eigene Einspruch: Art der Strafe und was die Person schrieb - ohne Begründung der Strafe und ohne Kennungen der Leitung."""
    appeal = row.get("appeal") or {}
    return {"sanction_id": row.get("id"), "kind": row.get("kind"), "season_id": row.get("season_id"),
            "appeal": {key: appeal.get(key) for key in ("at", "text", "state", "decided_at", "note")}}


async def _paged(collection, query: dict):
    """Alle Zeilen, seitenweise nach ``_id`` - ohne Obergrenze und ohne alles auf einmal im Speicher."""
    last = None
    while True:
        page_query = query if last is None else {"$and": [query, {"_id": {"$gt": last}}]}
        page = await collection.find(page_query).sort("_id", 1).limit(EXPORT_PAGE).to_list(EXPORT_PAGE)
        for row in page:
            yield row
        if len(page) < EXPORT_PAGE or "_id" not in page[-1]:
            return
        last = page[-1]["_id"]


def _rows(collection, query: dict, shape=_clean):
    async def produce():
        async for row in _paged(collection, query):
            yield shape(row)
    return ("list", produce)


def _value(make):
    return ("value", make)


# Externe Serien (#1741): Teilnahmen und Aliase hängen an Vereinsprofilen, nicht am Konto. In die Auskunft kommt, was
# an einem eigenen Profil hängt - ohne die Kennung, wer einen Alias bestätigt hat.
SERIES_PARTICIPATION = ("id", "series_id", "name", "start_number", "default_team", "kind", "link", "profile_id",
                        "is_club_member", "name_hidden", "created_at", "updated_at")
SERIES_ALIAS = ("id", "name", "name_normalized", "game_id", "target", "profile_id", "source", "confirmed_at", "created_at")


def _own_profile_rows(db, user_id: str, collection, fields: tuple[str, ...]):
    async def produce():
        own = [row["id"] async for row in _paged(db.club_member_profiles, {"user_id": user_id}) if row.get("id")]
        if not own:
            return
        async for row in _paged(collection, {"profile_id": {"$in": own}}):
            yield {key: row[key] for key in fields if key in row}
    return ("list", produce)


def _dissolved_team(user_id: str):
    def shape(row: dict) -> dict:
        role = "leader" if row.get("leader_id") == user_id else "co_leader" if user_id in (row.get("co_leader_ids") or []) else "member"
        fields = ("id", "name", "tag", "description", "is_public", "logo_url", "banner_url", "discord_link", "created_at", "dissolved_at", "purge_at")
        return {**{key: row[key] for key in fields if key in row}, "my_role": role}
    return shape


def _chat_rows(db, user_id: str):
    async def own_chat_messages():
        for name in ("team_chat_messages", "match_chat_messages", "tournament_chat_messages"):
            async for row in _paged(getattr(db, name), {"user_id": user_id}):
                place = {key: row[key] for key in CHAT_PLACE if row.get(key)}
                yield {"chat": name.removesuffix("_chat_messages"), **place, **{key: row.get(key) for key in OWN_MESSAGE if key != "read_at"},
                       "attachments": len(row.get("attachments") or [])}
    return ("list", own_chat_messages)


async def _user_data_sections(db, user_id: str) -> list[tuple[str, tuple]]:
    """Die Auskunft als Abschnitte. Der Aufbau ist billig; gelesen wird erst beim Schreiben (``_stream``)."""
    from services.event_photos import EXPORT_FIELDS as GALLERY_FIELDS

    user = await db.users.find_one({"id": user_id})
    if not user:
        raise HTTPException(404, "Konto nicht gefunden")
    user = _clean(user)
    email = user.get("email", "")
    me = {"user_id": user_id}

    async def matches():
        registration_ids = [row["id"] async for row in _paged(db.tournament_registrations, me) if row.get("id")]
        # Liga-Verfahren (#1619, E.2): die eigene Meldung, Stellungnahme und MOSS-Anforderung vollständig - von Verfahren anderer
        # nur, dass es sie gibt. Diese Route streamt und ist vom Wächter der Antworten ausgenommen, sie kürzt hier selbst.
        from services.league_procedures import export_view
        return export_view(await registration_match_snapshot(db, registration_ids, limit=None), user_id)

    async def league_appearances():
        return await league_appearance_snapshot(db, user_id)

    async def stamp():
        return now_utc().isoformat()

    async def one(collection, query):
        row = await collection.find_one(query)
        return _clean(row) if row else None

    async def static(value):
        return value

    return [
        ("format_version", _value(lambda: static(5))),
        ("exported_at", _value(stamp)),
        ("user", _value(lambda: static(user))),
        ("consent_records", _rows(db.consent_records, me)),
        ("membership", _value(lambda: one(db.memberships, me))),
        ("social_accounts", _rows(db.user_socials, me)),
        ("platform_links", _rows(db.platform_links, me)),
        ("tournament_registrations", _rows(db.tournament_registrations, me)),
        # Liga-Kader (#2108): die festgehaltene Spiel-ID je Season samt Freigaben.
        ("league_rosters", _rows(db.league_rosters, me)),
        ("league_transfers", _rows(db.league_transfers, me)),
        # Selbstanmeldung (#2205): Anträge, in denen die Person steht, mit den eigenen Zustimmungen und Schritten, ohne Kennungen anderer.
        ("league_applications", _rows(db.league_applications, league_applications.export_query(user_id), league_applications.export_row(user_id))),
        # Season abgesagt bzw. Absage zurückgenommen (#2745): als Leitung nur die eigenen Schritte mit Zeit und Grund.
        ("league_season_cancels", _rows(db.league_seasons, league_season_cancel.export_query(user_id), league_season_cancel.export_row(user_id))),
        # Staffel einzeln abgesagt bzw. Absage zurückgenommen (#2766): ebenso nur die eigenen Schritte.
        ("league_staffel_cancels", _rows(db.tournaments, league_staffel_restore.export_query(user_id), league_staffel_restore.export_row(user_id))),
        # Spielberechtigung (#2204): Spiele, in denen die Person auf einer Aufstellung oder Teilnehmerliste steht - nur die eigene Zugehörigkeit.
        ("league_appearances", _value(league_appearances)),
        # Liga-Termine (#2194): eigene Verschiebungsanträge mit Grund, eigene Antworten; als Leitung nur der Vorgang.
        ("league_schedule", _value(lambda: league_schedule.export_snapshot(db, user_id))),
        # Liga-Check-in (#1652): eigene Check-ins, eigene Anwesenheit, eigener Start; als Leitung nur der Vorgang.
        ("league_checkin", _value(lambda: match_flow.export_snapshot(db, user_id))),
        # Regelwerk (#1646): welcher Fassung die Person für welches Co-Team zugestimmt hat.
        ("league_rule_consents", _rows(db.league_rule_consents, me)),
        ("competition_matches", _value(matches)),
        # Begleitpersonen (#2615) nur so, wie die Person sie sieht - ohne fremdes Konto und Link-Kennung.
        ("event_registrations", _rows(db.event_registrations, me, lambda row: event_companions.export_registration(_clean(row)))),
        # Begleitperson mit Konto (#2615): bei welchem Event sie mit welchem Namen eingetragen ist.
        ("event_companions", _value(lambda: event_companions.export_for_account(db, user_id))),
        # Abstimmung im Event (#2612): die eigenen Stimmen - welche Antworten die Person gewählt hat.
        ("event_poll_votes", _rows(db.event_poll_votes, me)),
        # Live-Abstimmung (#1670): bei welcher Antwort die Person steht und ob sie gewonnen hat.
        ("event_poll_people", _value(lambda: event_polls.export_people(db, user_id))),
        # Getränke-Strichliste (#2616): die eigenen Striche samt Zurücknehmen und der Stand „bezahlt“ - ohne Kennungen anderer.
        ("event_tally_marks", _rows(db.event_tally_marks, me, event_tally.export_mark)),
        ("event_tally_payments", _rows(db.event_tally_payments, me, event_tally.export_payment)),
        # Dienstplan (#2635): die eigenen Dienst- und Pausenblöcke; als Ansprechperson Event, Bereich und das eigene Telefon.
        ("duty_shifts", _rows(db.duty_shifts, me, duty_roster.export_shift)),
        ("duty_contacts", _value(lambda: duty_roster.export_contacts(db, user_id))),
        # Änderungswünsche (#2635, Stufe 2): eigene mit Begründung und Antwort; als Tausch-Ziel ohne Begründung der anderen Person.
        ("duty_requests", _value(lambda: duty_requests.export_rows(db, user_id))),
        # Schicht-Wünsche (#2718): je Tag die eigene Wahl und Notiz.
        ("duty_shift_wishes", _value(lambda: duty_shift_wishes.export_rows(db, user_id))),
        ("f1_lap_times", _rows(db.f1_lap_times, me)),
        ("teams", _rows(db.teams, {"$or": [{"member_ids": user_id}, {"leader_id": user_id}]}, lambda row: _clean(row, "join_code"))),
        # Aufgelöste Teams (#2128, TM8), solange sie wiederherstellbar sind: das Team und die eigene Rolle darin - keine
        # Kennungen anderer Personen.
        ("dissolved_teams", _rows(db.dissolved_teams, {"$or": [{"member_ids": user_id}, {"leader_id": user_id}]}, _dissolved_team(user_id))),
        ("team_memberships", _rows(db.team_members, me)),
        ("team_invites", _rows(db.team_invites, me)),
        ("achievements", _rows(db.user_achievements, me)),
        # Was für die Erfolge gezählt wurde (#616, #678): der Stand aller Zähler, die Signale je Tag (Kürbis,
        # Fledermäuse, Schneeflocken …), gelesene News, geöffnete Streams und gegebenes GG - nur Zahlen und Zeitpunkte.
        ("achievement_counters", _value(lambda: one(db.user_achievement_stats, me))),
        ("achievement_signals", _rows(db.user_signals, me)),
        ("news_reads", _rows(db.news_reads, me)),
        ("stream_watches", _rows(db.stream_watches, me)),
        # Zeremonie einmal je Konto (#2450): gesehener Level-Stand, gesehene Neuberechnungen, erster Abruf.
        ("ceremony_seen", _rows(db.ceremony_seen, me)),
        # Adventkalender (#641): welches Türchen wann geöffnet wurde - beim Quiz nur, dass mitgemacht wurde.
        ("advent_openings", _rows(db.advent_openings, me)),
        # Ostereiersuche (#646): welche Eier wann gefunden wurden und der Korb.
        ("easter_finds", _rows(db.easter_finds, me)),
        ("easter_progress", _rows(db.easter_progress, me)),
        # Verlosungen (#641): wo die Person mitmacht. Ein Gewinn steht bei ``prize_pickups``.
        ("raffle_entries", _rows(db.season_raffle_entries, me)),
        ("commendations_given", _rows(db.match_commendations, {"from_user_id": user_id})),
        ("season_points", _rows(db.season_points, me)),
        ("prize_pickups", _rows(db.prize_pickups, me)),
        ("notifications", _rows(db.notifications, me)),
        # Sammel-Mail (#1662): was für die nächste Sammel-Mail bereitliegt oder schon darin stand.
        ("mail_digest_items", _rows(db.mail_digest_items, me)),
        ("direct_messages", _rows(db.direct_messages, {"$or": [{"sender_id": user_id}, {"recipient_id": user_id}]},
                                  _direct_message(user_id))),
        ("friendships", _rows(db.friendships, {"$or": [{"requester_id": user_id}, {"recipient_id": user_id}]})),
        # Seit Fassung 5 nur, wen die Person blockiert hat - wer sie blockiert, erfährt sie auch sonst nicht.
        ("blocks", _rows(db.user_blocks, {"blocker_id": user_id})),
        ("moderation_reports", _rows(db.user_reports, {"$or": [{"reporter_id": user_id}, {"target_user_id": user_id}]},
                                     _report(user_id))),
        # Wer im Betrieb quittiert bzw. gelöst hat (#2447), ist eine andere Person - wie die übrigen fremden ``*_by``.
        ("email_logs", _rows(db.email_logs, {"to": email}, lambda row: _clean(row, *OPS_ACTOR_FIELDS))),
        ("mobile_devices", _rows(db.mobile_push_tokens, me, lambda row: _clean(row, "token"))),
        # Browser-Benachrichtigungen (#1163): welcher Browser, seit wann - ohne Adresse und Schlüssel beim Push-Dienst.
        ("web_push_browsers", _rows(db.web_push_subscriptions, me,
                                    _pick("browser", "private_content", "created_at", "updated_at", "last_sent_at"))),
        ("mobile_client_logs", _rows(db.mobile_client_logs, me, lambda row: _clean(row, *OPS_ACTOR_FIELDS))),
        ("audit_trail", _rows(db.audit_logs, {"$or": [{"actor_id": user_id}, {"target_id": user_id}]}, _audit_entry(user_id))),
        # Nachrichten an alle Angemeldeten eines Events (#1372), die die Person als Turnierleitung geschickt hat.
        ("event_messages_sent", _rows(db.event_messages, {"actor_id": user_id}, _pick("id", "event_id", "text", "recipient_count", "created_at"))),
        # Seit Fassung 3 (#928): was bisher weder in der Auskunft stand noch beim Löschen aufgeräumt wurde.
        ("xp", _value(lambda: one(db.user_xp, me))),
        ("xp_events", _rows(db.xp_events, me)),
        ("directory_profiles", _rows(db.club_member_profiles, me)),
        ("membership_applications", _rows(db.membership_applications, me)),
        ("membership_invitations", _rows(db.membership_invitations, me)),
        ("board_positions", _rows(db.board_positions, {"$or": [me, {"deputy_user_id": user_id}]})),
        ("tournament_staff", _rows(db.tournament_staff_assignments, me)),
        ("league_staff", _rows(db.league_staff, me)),
        ("moderation_items", _rows(db.moderation_items, me)),
        ("discord_activity", _rows(db.discord_activity, me)),
        # Statistik je Server (#631): an welchen Tagen das Konto auf welchem Server geschrieben hat - höchstens 35 Tage zurück.
        ("discord_activity_servers", _rows(db.discord_guild_active, me)),
        ("discord_memberships", _rows(db.discord_memberships, me)),
        # Seit Fassung 4: der Einlass bei der Generalversammlung (#845) - die eigene Anwesenheit, und wo man als
        # Vorstand selbst eingelassen hat (nur der Vorgang, nie der Name der anderen Person). Seit #2691 auch der Moment des
        # Einlasses und ob man als Erste oder Erster eingelassen wurde (Erfolg „Erste/r im Saal“).
        ("meeting_admissions", _rows(db.meeting_admissions, me,
                                     _pick("meeting_id", "name", "state", "voting", "reason", "arrived", "admitted_at", "first", "first_round", "updated_at"))),
        ("meeting_admissions_recorded", _rows(db.meeting_admissions, {"by": user_id}, _pick("meeting_id", "state", "updated_at"))),
        ("uploads", _rows(db.media_uploads, {"owner_id": user_id}, _pick(*UPLOAD))),
        # Eingesandte Galerie-Fotos (#1186): Album, Stand, „Foto: Name“ gewünscht und wann eingewilligt - ohne Datei.
        ("gallery_submissions", _rows(db.gallery_submissions, {"owner_id": user_id}, _pick(*GALLERY_FIELDS))),
        # Seit Fassung 5 (#1030): alles, was services/personal_data.py als Daten über die Person führt.
        # Sitzungen mit Gerät, Browser und IP-Adresse - ohne die Kennungen der Anmeldetokens.
        ("sessions", _rows(db.auth_sessions, me, lambda row: _clean(row, "current_jti", "family_id"))),
        ("passkeys", _rows(db.passkeys, me, _pick("id", "name", "kind", "created_at", "last_used_at"))),
        ("access_links", _rows(db.access_links, {"$or": [me] + ([{"email": email}] if email else [])})),
        ("consent_decisions", _rows(db.consent_decisions, me)),
        ("chat_reads", _rows(db.chat_reads, me)),
        ("document_opens", _rows(db.document_opens, me)),
        ("year_review_notices", _rows(db.year_review_notices, me)),
        ("feedback_answered", _rows(db.feedback_receipts, me)),
        ("chat_messages", _chat_rows(db, user_id)),
        ("chat_attachments", _rows(db.chat_attachments, {"owner_id": user_id}, _pick(*ATTACHMENT))),
        ("moderation_strikes", _rows(db.moderation_strikes, me, lambda row: _clean(row, "moderator_id", "revoked_by"))),
        ("moderation_sanctions", _rows(db.moderation_sanctions, me, _sanction)),
        # Discord-Maßnahmen (#2254): Bann, Kick, Timeout auf einem Server des Vereins - ohne wer es war.
        ("discord_moderation", _rows(db.discord_moderation_log, me, discord_modlog.export_row)),
        # Strafen im Wettbewerb (E.3): gegen die Person verhängte Strafen der Liga mit dem eigenen Einspruch.
        ("competition_sanctions", _rows(db.competition_sanctions, me, _league_sanction)),
        # … und der eigene Einspruch gegen die Strafe eines Co-Teams (Captain, Vertreter, Hauptteam-Leitung).
        ("competition_sanction_appeals", _rows(db.competition_sanctions, team_appeal_query(user_id), _team_appeal)),
        # Nur, was angemeldet geschrieben wurde: eine Anfrage ohne Konto lässt sich der Person nicht sicher zuordnen.
        # Interne Notiz und wer in der Verwaltung zuständig war, bleiben draußen; die Antworten bekam die Person ohnehin (#2131).
        ("contact_messages", _rows(db.contact_messages, me, lambda row: {**_clean(row, "internal_note", "answered_by", "assigned_to"),
                                                                          "replies": [{"at": reply.get("at"), "text": reply.get("text")} for reply in row.get("replies") or []]})),
        # Ticket-Räume im Discord (#2252): Thema, Server, Stand und Fristen - der Verlauf steht schon bei den Anfragen.
        ("discord_tickets", _rows(db.discord_tickets, me, _pick("contact_id", "topic", "guild_id", "channel_id", "mode", "state", "created_at",
                                                              "closed_at", "delete_after", "deleted_at"))),
        # Was die Verwaltung bei den Erfolgen für die Person vermerkt hat - ohne den Namen der Verwalterin.
        ("achievement_log", _rows(db.achievement_events, me, _pick("id", "kind", "at", "tier_code", "tier_name", "note"))),
        ("stickers", _rows(db.user_stickers, me)),
        ("stream_sessions", _rows(db.twitch_stream_sessions, me)),
        ("stream_announcements", _rows(db.tournament_stream_announcements, me)),
        ("dolibarr_links", _rows(db.dolibarr_links, me, lambda row: _clean(row, "member_key"))),
        ("dolibarr_identities", _rows(db.dolibarr_identities, me)),
        ("dolibarr_honours", _rows(db.dolibarr_honours, me)),
        # Wunschnummer (#2034) mit Verlauf und Anträgen - ohne die Kennung, wer im Vorstand entschieden hat.
        ("jersey_number", _rows(db.jersey_numbers, me, lambda row: _clean(row, "number_key"))),
        ("jersey_number_requests", _rows(db.jersey_number_requests, me, lambda row: _clean(row, "decided_by"))),
        ("billing_orders", _rows(db.billing_orders, me)),
        ("billing_customers", _rows(db.billing_customers, me)),
        # Shop (#1703): Bestellungen mit Anschriften und Beträgen, Positionen mit Gamertag sowie gedruckter
        # Vereinsnummer samt Einwilligung (#2150), der Warenkorb - ohne die
        # internen Schlüssel gegen Doppelbestellungen.
        ("shop_orders", _rows(db.shop_orders, me, lambda row: _clean(row, "idempotency_key", "request_hash"))),
        ("shop_order_items", _rows(db.shop_order_items, me)),
        ("shop_cart", _rows(db.shop_carts, me)),
        # Gamertag-Mockups der Kasse (#1710): Produkt, Variante, Stand und Bestellung - ohne Ablageort der Bilder.
        ("shop_buyer_mockups", _rows(db.shop_buyer_mockups, me, _pick(
            "id", "product_id", "variant_id", "color", "state", "created_at", "finished_at", "order_id"))),
        # Vereins-T-Shirt beim Erstbeitritt (#2963): Größe, Stand und Verlauf - ohne den Anspruch des Jobs.
        ("club_shirt", _rows(db.club_shirts, me, lambda row: _clean(row, "claim"))),
        # Gamertag- und Nummerndateien der eigenen Bestellungen (#1711, #2150: ``kind`` „number“) - ohne
        # Zufallsschlüssel und Ablageort.
        ("shop_gamertag_files", _rows(db.shop_gamertag_files, me, _pick(
            "id", "kind", "purpose", "order_id", "order_item_id", "sha256", "width_px", "height_px", "dpi",
            "text_height_in", "color_key", "created_at", "public_disabled_at", "erase_pending_at", "file_deleted_at"))),
        # Druckdateien der eigenen Bestellungen mit Gamertag bzw. Nummer (#2069) - ohne Zufallsschlüssel und Ablageort.
        ("shop_print_files", _rows(db.shop_print_files, me, _pick(
            "id", "purpose", "order_id", "order_item_id", "placement", "color", "sha256", "width_px", "height_px",
            "dpi", "created_at", "public_disabled_at", "erase_pending_at", "file_deleted_at"))),
        ("match_reports", _rows(db.match_reports_v2, {"reporter_user_id": user_id})),
        ("schedule_proposals", _rows(db.match_schedule_proposals, {"actor_user_id": user_id}, _pick(*PROPOSAL))),
        ("match_proof_photos", _rows(db.match_proof_photos, {"owner_id": user_id}, _pick(*PROOF_PHOTO))),
        ("f1_staff", _rows(db.f1_staff_assignments, me)),
        # Captain einer externen Serie (#1741, #1749): je Serie die Aufgabe, ob veröffentlicht werden darf, und der Ablauf.
        ("reference_series_staff", _rows(db.reference_series_staff, me)),
        ("reference_participations", _own_profile_rows(db, user_id, db.reference_participants, SERIES_PARTICIPATION)),
        ("reference_aliases", _own_profile_rows(db, user_id, db.reference_aliases, SERIES_ALIAS)),
        ("season_standings", _rows(db.season_standings, me)),
        ("season_rank_history", _rows(db.season_rank_snapshots, me)),
        ("upload_events", _rows(db.upload_events, {"owner_id": user_id}, _pick(*UPLOAD_EVENT))),
    ]


def _json_default(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value)


def _dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False, default=_json_default)


async def _stream(sections):
    """Die Auskunft als ein JSON-Objekt, Zeile für Zeile geschrieben - auch tausende Einträge je Liste."""
    yield b"{"
    for index, (key, (kind, make)) in enumerate(sections):
        yield f"{',' if index else ''}{_dumps(key)}:".encode()
        if kind == "value":
            yield _dumps(await make()).encode()
            continue
        yield b"["
        first = True
        async for row in make():
            yield f"{'' if first else ','}{_dumps(row)}".encode()
            first = False
        yield b"]"
    yield b"}"


async def _user_data_export(db, user_id: str) -> dict:
    """Die ganze Auskunft als ``dict`` - für Tests und Aufrufe im Haus; die Route streamt."""
    return json.loads(b"".join([chunk async for chunk in _stream(await _user_data_sections(db, user_id))]))


async def _anonymize_user_data(db, user_id: str, actor_id: str, action: str) -> None:
    user = await db.users.find_one({"id": user_id})
    if not user:
        raise HTTPException(404, "Konto nicht gefunden")
    now = now_utc().isoformat()
    anonymous_email = f"deleted_{user_id[:12]}@deleted.invalid"
    anonymous_username = f"deleted_{user_id[:12]}"
    # Jedes Profilfeld geht (#2118) - die Liste leitet ``account_erasure`` aus dem Profilformular ab.
    update = account_erasure.anonymized_account_update(now)
    update["$set"].update({"email": anonymous_email, "username": anonymous_username})
    await db.users.update_one({"id": user_id}, update)
    for collection in (db.refresh_tokens, db.auth_sessions, db.email_verification_tokens,
                       db.password_reset_tokens, db.mfa_login_challenges, db.mobile_push_tokens,
                       db.web_push_subscriptions,
                       db.mobile_client_logs, db.notifications, db.user_socials,
                       db.passkeys, db.passkey_challenges, db.platform_links, db.platform_link_flows,
                       # Verhalten, das nur für die Erfolge gezählt wurde (#616, #678) - ohne Konto ohne Zweck.
                       # Das gegebene GG bleibt: es gehört zum Match wie das Ergebnis, und das Lob der anderen Seite
                       # soll nicht verschwinden, weil jemand sein Konto löscht.
                       db.user_signals, db.news_reads, db.stream_watches, db.user_achievement_stats, db.advent_openings,
                       db.easter_finds, db.easter_progress,
                       # Teilnahmen an Verlosungen: wer kein Konto mehr hat, kann nicht gewinnen.
                       db.season_raffle_entries):
        await collection.delete_many({"user_id": user_id})
    await db.friendships.delete_many({"$or": [{"requester_id": user_id}, {"recipient_id": user_id}]})
    await db.user_blocks.delete_many({"$or": [{"blocker_id": user_id}, {"blocked_id": user_id}]})
    await db.direct_messages.update_many({"sender_id": user_id}, {"$set": {"message": "[Nachricht gelöscht]", "sender_anonymized": True}})
    await db.team_chat_messages.update_many({"user_id": user_id}, {"$set": {"message": "[Nachricht gelöscht]", "author_anonymized": True}})
    await db.match_chat_messages.update_many({"user_id": user_id}, {"$set": {"message": "[Nachricht gelöscht]", "author_anonymized": True}})
    await db.tournament_chat_messages.update_many({"user_id": user_id}, {"$set": {"message": "[Nachricht gelöscht]", "author_anonymized": True}})
    from services.chat_attachments import delete_user_attachments
    await delete_user_attachments(db, user_id)
    # Nachweise zu Spielen (#1157, #2360): Dateien und Einträge weg; Meldungen behalten nur die (dann tote) Kennung. Nur ein
    # MOSS-Nachweis in einem laufenden Verfahren bleibt ohne Bezug zur Person, bis es abgeschlossen ist (Art. 17 Abs. 3 lit. e).
    from services.match_proof_retention import delete_for_user as delete_user_proofs
    await delete_user_proofs(db, user_id)
    # Eingesandte Galerie-Fotos (#1186): offene samt Dateien weg, „Foto: Name“ an freigegebenen weg.
    from services.event_photos import delete_for_user as delete_user_photo_submissions
    await delete_user_photo_submissions(db, user_id)
    await db.email_logs.update_many({"to": user.get("email")}, {"$set": {"to": anonymous_email, "recipient_anonymized": True}})
    await db.memberships.update_many({"user_id": user_id}, {"$set": {
        "email": anonymous_email, "first_name": None, "last_name": None, "phone": None,
        "address": None, "member_status": "former", "updated_at": now,
    }})
    # Dolibarr (#316, #296): Zuordnung lösen, Rechnungs-Stand vergessen - das Mitglied selbst bleibt in Dolibarr.
    await db.dolibarr_links.update_many({"user_id": user_id}, {"$set": {"status": "revoked", "updated_at": now}, "$unset": {"member_key": ""}})
    await db.dolibarr_invoice_cache.delete_many({"user_id": user_id})
    # Abrechnung (#322): Belege bleiben in Dolibarr; der Auftrag hier behält Betrag und Nummer, verliert Name und E-Mail.
    from services.billing_orders import anonymize_user as anonymize_billing
    await anonymize_billing(db, user_id)
    # Shop (#1703): Beträge bleiben, Anschriften und Gamertag gehen, der Warenkorb wird gelöscht.
    from services.shop_orders import anonymize_user as anonymize_shop
    await anonymize_shop(db, user_id)
    # Gamertag-Druckdateien (#1711): das PNG zeigt den Namen - Adresse aus und Datei weg, sobald Printful sie nicht braucht.
    from services.shop_gamertag import erase_for_user as erase_gamertag_files
    await erase_gamertag_files(db, user_id)
    # Druckdateien mit Gamertag (#2069): dasselbe für die zusammengesetzte Datei je Bestellposition.
    from services.shop_print_files import erase_for_user as erase_print_files
    await erase_print_files(db, user_id)
    # Gamertag-Mockups der Kasse (#1710): das Bild zeigt den Namen - Bild und Zeile weg.
    from services.shop_buyer_mockups import erase_for_user as erase_buyer_mockups
    await erase_buyer_mockups(db, user_id)
    # Muss vor dem Aufräumen stehen: danach ist der Eintrag weg, auf den die Posten zeigen.
    orphaned_posts = await account_erasure.posts_on_own_entry(db, user_id)
    # Alles außerhalb des Kontos (#928): Verzeichnis, Anträge, Anmeldungen, XP, Zugänge und die eigenen Bilder.
    erased = await account_erasure.erase_related(db, user, now)
    # Kontaktanfragen ohne Konto mit derselben Adresse bleiben unberührt (nicht sicher zuzuordnen) - die Zahl steht hier,
    # damit der Vorstand sie bei einem Löschwunsch per Hand prüfen kann.
    await db.audit_logs.insert_one({
        "id": new_id(), "action": action, "actor_id": actor_id, "target_id": user_id,
        "data": {"personal_data_removed": True, "unlinked_contact_messages": erased["unlinked_contact_messages"],
                 **({"board_posts_to_fill": orphaned_posts} if orphaned_posts else {})}, "created_at": now,
    })


@dsgvo_router.get("/export-my-data")
async def export_my_data(me: dict = Depends(get_current_user)):
    db = get_db()
    sections = await _user_data_sections(db, me["id"])
    # Datenbewusst (#2338): wer seine Daten holt, hat sich um seine Privatsphäre gekümmert.
    await db.users.update_one({"id": me["id"]}, {"$set": {"data_exported_at": now_utc().isoformat()}})
    from services.achievement_queue import request_evaluation
    await request_evaluation([me["id"]], "data_export", sources={"profile"})
    return StreamingResponse(_stream(sections), media_type="application/json")


@dsgvo_router.get("/anonymize-me/check")
async def anonymize_me_check(me: dict = Depends(get_current_user)):
    """Was das eigene Löschen aufhält (#2113, L-C5): Rollen in Teams und Co-Teams, je mit dem Weg - die Seite zeigt sie
    vor der Rückfrage. Leer heißt: Löschen geht."""
    from services import erasure_blockers
    db = get_db()
    rows = await erasure_blockers.blockers(db, me["id"], me.get("role"))
    closing = await erasure_blockers.way_out(db) if rows else None
    return {"can_erase": not rows, "blockers": rows, "message": erasure_blockers.message(rows, closing), "closing": closing}


@dsgvo_router.post("/anonymize-me")
async def anonymize_me(me: dict = Depends(get_current_user)):
    """Anonymize own account but keep tournament history for statistical integrity."""
    db = get_db()
    # Erst die Rollen in Teams abgeben (#2113, L-C5) - sonst stünde ein gelöschtes Konto als Teamleitung da.
    from services import erasure_blockers
    rows = await erasure_blockers.blockers(db, me["id"], me.get("role"))
    if rows:
        raise HTTPException(409, erasure_blockers.message(rows, await erasure_blockers.way_out(db)))
    await _anonymize_user_data(db, me["id"], me["id"], "user.self_anonymize")
    return {"ok": True}


@dsgvo_router.post("/admin/anonymize/{user_id}")
async def admin_anonymize(user_id: str, me: dict = Depends(require_super())):
    db = get_db()
    # Das eigene Konto läuft über die Datenschutzseite - mit denselben Regeln wie dort (#2125).
    if user_id == me["id"]:
        raise HTTPException(400, "Nutze für dein eigenes Konto die Datenschutzseite.")
    target = await db.users.find_one({"id": user_id}, {"_id": 0, "role": 1})
    if target and target.get("role") == "superadmin":
        raise HTTPException(403, "Andere Superadmins dürfen nicht anonymisiert werden.")
    await _anonymize_user_data(db, user_id, me["id"], "user.admin_anonymize")
    return {"ok": True}
