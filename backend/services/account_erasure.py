"""Was beim Löschen eines Kontos über das Konto selbst hinaus aufgeräumt wird (#928).

Je Sammlung eine Entscheidung - die vollständige Liste führt ``services/personal_data.py`` (ein Test verlangt jede
Sammlung dort, #1029). Sie steht für Betroffene in der Datenschutzerklärung (``site_texts``, Abschnitt „Konto löschen“)
und für den Betreiber in ``DATA_PROTECTION.md``:

- **Gelöscht**, weil ohne Konto ohne Zweck: XP und ihre Ereignisse, Erfolge, Einladungen zur Mitgliedschaft und in
  Teams, die Tokens der Mitgliedskarte, der persönliche Kalender-Link (#1189), Discord-Aktivität und -Zugehörigkeit,
  die Warteschlangen der Erfolge, Stream-Zustände, Aufgaben im Turnier- und F1-Team und als Captain einer externen
  Serie, Lesestände, Sticker, die Verbindung zur Mitgliederakte, der selbst angelegte Eintrag im Mitgliederverzeichnis
  (samt Aliasen externer Serien darauf) und die eigenen Bilder.
- **Überschrieben**, weil die Zeile als Zählung oder Nachweis bleibt: Anmeldungen zu Events und Turnieren, Striche
  der Getränke-Strichliste samt „bezahlt“ (#2616), Mitgliedsanträge, Rundenzeiten, Gewinne, die Textauszüge der Moderation, Zugangslinks, Kontaktanfragen und
  gespeicherte Namen (News-Beitrag, Protokoll der Erfolge, Daten im Adminprotokoll).
- **Gelöst**, nicht gelöscht: Vorstandsposten sowie redaktionelle und aus der Mitgliederverwaltung stammende
  Einträge im Verzeichnis verlieren nur die Verknüpfung zum Konto - sie gehören dem Verein. Ebenso der Einlass bei
  einer Generalversammlung (``meeting_admissions``, #845): die Anwesenheit ist Sache des Vereins; wer als Vorstand
  selbst eingelassen hat, steht dort danach ohne Namen. Teilnehmer externer Serien, die auf den selbst angelegten
  Eintrag zeigten (#1741), werden extern und ihr Name ausgeblendet - Ergebnis und Tabelle bleiben.
"""
from __future__ import annotations

import errno
import logging
import pathlib
import re
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from pymongo import ReturnDocument

from models import now_utc
from services import media_audit, uploads_inventory
from services.image_variants import VARIANT_WIDTHS, variant_path
from storage import PRIVATE_DOC_DIR, PUBLIC_UPLOAD_DIR, QUARANTINE_DIR, UPLOAD_DIR

logger = logging.getLogger(__name__)

GONE = "Gelöschter User"
DELETED_TEXT = "[Nachricht gelöscht]"

# Zeilen, die nur mit Konto einen Zweck haben: Verhalten, Zustände und Zugänge.
PURGED = (
    "user_xp", "xp_events", "membership_invitations", "member_card_tokens", "discord_activity", "discord_guild_active", "discord_memberships", "discord_rank_ups",
    "achievement_eval_queue", "live_streams", "twitch_stream_sessions", "tournament_staff_assignments", "league_staff", "calendar_feed_tokens",
    # Seit #1029: Lesestände, Einladungen in Teams, Erfolge samt Warteschlange, Sticker, Verlauf der Saisonränge, Merker zu
    # Jahresrückblick, Feedback und Stream-Ankündigungen, F1-Aufgaben und die Verbindung zur Mitgliederakte samt Ehrungen.
    "chat_reads", "document_opens", "team_invites", "user_achievements", "achievement_outbox", "user_stickers", "season_rank_snapshots",
    "year_review_notices", "feedback_receipts", "tournament_stream_announcements", "f1_staff_assignments", "dolibarr_identities",
    "dolibarr_honours",
    # Seit #2450: was die Person von den Zeremonien schon gesehen hat.
    "ceremony_seen",
    # Seit #1585: der Platz in der Liste „Am Start / Als Nächstes“ einer Fast Lap.
    "f1_queue",
    # Seit #1741: Captain einer externen Serie.
    "reference_series_staff",
    # Seit #2108: die festgehaltene Spiel-ID je Liga-Season - Aufstellungen und Ergebnisse bleiben ohne sie.
    "league_rosters",
    # Seit #2204: Transfer-Anträge der Person.
    "league_transfers",
    # Seit #2963: Vereins-T-Shirt beim Erstbeitritt (Größe, Stand) - die Bestellung bleibt wie jede Shop-Bestellung.
    "club_shirts",
    # Seit #1646: Zustimmung zu einer Regelversion - das Co-Team wird danach neu gefragt.
    "league_rule_consents",
    # Seit #1662: gesammelte Mails und die Läufe der Sammel-Mail.
    "mail_digest_items", "mail_digest_runs",
    # Seit #2612: die eigenen Stimmen bei Abstimmungen am Event - das Ergebnis zählt danach ohne sie.
    "event_poll_votes",
    # Seit #1685: das eigene Übungsturnier der Helfer.
    "practice_drills",
    # Seit #1676: der Merker, dass die Erinnerung am Tag vorher verschickt ist.
    "event_day_before_sent",
)
# Angaben zur Person, die in den Daten des Adminprotokolls stehen können (#1029). Der Vorgang bleibt, die Angaben nicht.
AUDIT_PERSONAL_KEYS = ("display_name", "username", "real_name", "first_name", "last_name", "nickname", "email", "phone", "address",
                       "birth_date", "ingame_name")
# Nachweise, die nach der Löschung bleiben, aber nicht ewig (Entscheidung zu #1029): Einwilligungen, Moderationsfälle
# (Meldungen von und über die Person, Verwarnungen, Sperren), Ergebnismeldungen und angemeldet geschriebene Kontaktanfragen. Die Löschung setzt ``erase_after`` auf drei
# Jahre danach; der tägliche Job ``purge_expired_records`` löscht, was abgelaufen ist. Zeilen aktiver Konten tragen das
# Feld nie und laufen nicht ab. (Sammlung, Feld mit der Konto-ID)
RETENTION_YEARS = 3
RETAINED = (("consent_records", "user_id"), ("consent_decisions", "user_id"), ("moderation_strikes", "user_id"),
            ("moderation_sanctions", "user_id"), ("user_reports", "reporter_id"), ("user_reports", "target_user_id"),
            ("match_reports_v2", "reporter_user_id"),
            # Strafen im Wettbewerb (E.3): die gegen die Person verhängten - Strafen eines Co-Teams bleiben beim Co-Team.
            ("competition_sanctions", "user_id"))
RETAINED_COLLECTIONS = tuple(dict.fromkeys(name for name, _field in RETAINED)) + ("contact_messages",)
# Ein Antrag in diesen Zuständen läuft noch - ohne Konto ist er zurückgezogen (der Abgleich mit der
# Mitgliederverwaltung fasst ihn dann nicht mehr an).
OPEN_APPLICATIONS = ("pending", "submitting", "failed")

# Das Konto selbst (#2118): nach dem Löschen bekommen nur diese Felder einen festen, nichtssagenden Wert. Jedes andere
# Profilfeld - alles aus dem Profilformular (``models.UserUpdate``) und jedes leerbare Feld
# (``routes.user_routes.USER_NULLABLE_FIELDS``) - wird entfernt. Ein neues Profilfeld fällt so automatisch darunter;
# ``tests/test_anonymize_profile_fields_flow.py`` füllt jedes Feld und verlangt, dass es danach leer ist.
GONE_DISPLAY_NAME = "Gelöschter User"
ANONYMIZED_USER_VALUES = {
    "display_name": GONE_DISPLAY_NAME, "newsletter_consent": False, "notification_preferences": {},
    "privacy_public_profile": False, "privacy_achievements_public": False,
    "google_linked": False, "password_login_available": False, "email_verified": False,
    "is_active": False, "is_banned": True, "mfa_enabled": False, "password_hash": "!disabled",
}
# Felder außerhalb des Profilformulars, die die Person beschreiben oder ihr Konto bei anderen Diensten verraten. Die
# privaten Felder (Passwort, Zwei-Faktor, Google-Kennung) kommen dazu aus ``services/private_fields.py``.
EXTRA_PERSONAL_USER_FIELDS = (
    "google_email", "platform_verified",
    # Freunde beim Event (#1188): Wahl und Hinweis gehören zum Konto.
    "privacy_friends_see_registrations", "friends_registrations_hint_seen_at",
    # Abo-Hinweis „Mein Kalender“ (#1788).
    "calendar_subscribe_hint_seen_at",
    # Rundgang (#2690, services/onboarding.py): von selbst zeigen, gesehen, abgeschlossen, Hinweis geschlossen.
    "onboarding_auto", "onboarding_seen_at", "onboarding_completed_at", "onboarding_hint_closed_at",
    # Discord (#626, #567, #2118): Kennung des begrüßten Kontos, Zustand der Direktnachrichten, letzte Aktivität.
    "discord_servers_greeted_for", "discord_dm_blocked_at", "discord_last_message_at",
    # Mitgliederakte (#2118): welche Netzwerke geteilt wurden; Erfolge und Auszeichnung, die oben stehen sollten.
    "dolibarr_accounts_shared", "pinned_achievements", "featured_award_id", "last_twitch_live_at",
    # Titel neben dem Namen (F.4, #2214) und bis zu drei Embleme daneben (#2425).
    "featured_title_award_id", "featured_emblem_award_ids",
    # Datenbewusst (#2338): wann die Person ihre Privatsphäre eingestellt bzw. ihre Daten geholt hat.
    "privacy_reviewed_at", "data_exported_at",
    # Auf dem Laufenden: wann die Person ihre Benachrichtigungen selbst gespeichert hat.
    "notification_prefs_saved_at",
    # Geänderter Benutzername (#2700): frühere Namen samt Sperrfrist und wann zuletzt geändert, dazu der Schlüssel des
    # Namens für den eindeutigen Index - der Name wird beim Löschen ersetzt und soll danach für andere frei sein.
    "username_history", "username_changed_at", "username_lower",
    # Apple Wallet (#3243): die zufällige Seriennummer des Passes.
    "apple_wallet_serial",
)


def profile_fields_to_clear() -> set[str]:
    """Alle Profilfelder, die beim Löschen verschwinden - abgeleitet, nicht abgeschrieben."""
    from models import UserUpdate
    from services.private_fields import PRIVATE_USER_FIELDS
    from services.profile_fields import USER_NULLABLE_FIELDS

    fields = set(UserUpdate.model_fields) | set(USER_NULLABLE_FIELDS)
    fields |= set(EXTRA_PERSONAL_USER_FIELDS) | set(PRIVATE_USER_FIELDS)
    return fields - set(ANONYMIZED_USER_VALUES)


def anonymized_account_update(now: str) -> dict:
    """Das Update für das Konto selbst: feste Werte setzen, alle übrigen Profilfelder entfernen."""
    return {
        "$set": {**ANONYMIZED_USER_VALUES, "anonymized_at": now, "updated_at": now},
        "$unset": {field: "" for field in sorted(profile_fields_to_clear())},
    }


async def _directory(db, user_id: str, now: str) -> list[str]:
    """Der selbst angelegte Eintrag verschwindet samt Text; alle anderen gehören dem Verein und verlieren die Verknüpfung."""
    own = await db.club_member_profiles.find(
        {"user_id": user_id, "source": "member"}, {"_id": 0, "id": 1, "photo_url": 1, "cover_url": 1},
    ).to_list(50)
    if own:
        await db.club_member_profiles.delete_many({"id": {"$in": [row["id"] for row in own]}})
        await _series_links(db, [row["id"] for row in own], now)
    await db.club_member_profiles.update_many({"user_id": user_id}, {"$set": {"user_id": None, "updated_at": now}})
    return [row[field] for row in own for field in ("photo_url", "cover_url") if row.get(field)]


async def posts_on_own_entry(db, user_id: str) -> list[str]:
    """Vorstandsposten, die auf den selbst angelegten Verzeichnis-Eintrag zeigen. Geht der Eintrag mit dem Konto, stehen sie ohne
    Inhaber da - das Protokoll der Löschung nennt sie, damit der Vorstand sie neu besetzt (Aufräumen: #2174)."""
    own = [row["id"] async for row in db.club_member_profiles.find({"user_id": user_id, "source": "member"}, {"_id": 0, "id": 1})]
    if not own:
        return []
    positions = await db.board_positions.find({"$or": [{"user_id": {"$in": own}}, {"deputy_user_id": {"$in": own}}]}, {"_id": 0, "title_male": 1, "slug": 1}).to_list(50)
    return [row.get("title_male") or row.get("slug") or "Posten" for row in positions]


async def _series_links(db, profile_ids: list[str], now: str) -> None:
    """Externe Serien (#1741) zeigen auf Vereinsprofile, nie auf Konten. Geht das eigene Profil mit dem Konto, wird
    der Teilnehmer extern und sein Name (wie beim Veranstalter) ausgeblendet - Ergebnis und Tabelle bleiben; ein Alias
    auf das Profil hat keinen Zweck mehr. Einträge des Vereins im Verzeichnis bleiben und mit ihnen die Verknüpfung."""
    # Vorher merken, welche Teilnehmer es trifft: auch ihre Kopien in der Sicherung der Team-Liga (#2025) gehen mit.
    participant_ids = [row["id"] async for row in db.reference_participants.find(
        {"profile_id": {"$in": profile_ids}}, {"_id": 0, "id": 1})]
    # Gelernte Schreibweisen des Namens aus Bildern (#2012) gehen mit dem Namen.
    await db.reference_participants.update_many({"profile_id": {"$in": profile_ids}}, {"$set": {
        "profile_id": None, "link": "external", "is_club_member": False, "name_hidden": True, "read_aliases": [],
        "updated_at": now}})
    await db.reference_aliases.delete_many({"profile_id": {"$in": profile_ids}})
    # Die Sicherung der Team-Liga (#2025) folgt dem Original.
    from services import team_league_backup

    await team_league_backup.scrub_profiles(db, profile_ids, participant_ids)


async def _applications(db, user_id: str, now: str) -> None:
    await db.membership_applications.update_many({"user_id": user_id}, {
        "$set": {"motivation": None, "notes": None, "decision_note": None, "anonymized_at": now, "updated_at": now},
        "$unset": {"person": "", "birth": "", "fields": "", "consents": ""},
    })
    await db.membership_applications.update_many(
        {"user_id": user_id, "status": {"$in": list(OPEN_APPLICATIONS)}}, {"$set": {"status": "withdrawn", "withdrawn_at": now}},
    )


async def _registrations(db, user_id: str, now: str) -> None:
    """Die Anmeldung bleibt als Zählung und für den Turnierbaum - ohne die Kopien von Name, Adresse und Notizen.
    Begleitpersonen (#2615): die der Person gehen mit (Name, Mail, Link, Stimmen; die Zahl bleibt) - und war die Person
    selbst Begleitung mit Konto, verschwindet sie aus der fremden Anmeldung (der Platz bleibt)."""
    from services.event_companions import detach_account, erase_for_registrant

    await erase_for_registrant(db, user_id, now)
    await detach_account(db, user_id, now)
    await db.event_registrations.update_many(
        {"user_id": user_id}, {"$set": {"display_name": GONE, "email": None, "note": None, "internal_note": None, "anonymized_at": now}},
    )
    await db.tournament_registrations.update_many(
        {"user_id": user_id}, {"$set": {"ingame_name": None, "discord": None, "platform_id": None, "notes": None, "anonymized_at": now}},
    )
    # Ein Team behält seinen Namen; nur die Einzelanmeldung trug den der Person.
    await db.tournament_registrations.update_many(
        {"user_id": user_id, "registration_type": {"$ne": "team"}}, {"$set": {"display_name": GONE}},
    )


def erase_after(erased_at: str) -> datetime:
    """Drei Jahre nach der Löschung - am 29. Februar gelöscht heißt: am 28. Februar abgelaufen."""
    base = datetime.fromisoformat(str(erased_at))
    base = (base if base.tzinfo else base.replace(tzinfo=timezone.utc)).replace(microsecond=0)
    try:
        return base.replace(year=base.year + RETENTION_YEARS)
    except ValueError:
        return base.replace(year=base.year + RETENTION_YEARS, day=28)


async def _retention(db, user_id: str, until: datetime) -> None:
    """Frist für die Nachweise dieses Kontos - eine schon gesetzte bleibt (der Nachzug verschiebt sie nicht)."""
    for name, field in RETAINED:
        await getattr(db, name).update_many({field: user_id, "erase_after": {"$exists": False}}, {"$set": {"erase_after": until}})


async def purge_expired_records(db, now: datetime | None = None) -> int:
    """Der tägliche Job: Nachweise gelöschter Konten, deren Frist abgelaufen ist, endgültig löschen."""
    now = now or now_utc()
    removed = 0
    for name in RETAINED_COLLECTIONS:
        removed += (await getattr(db, name).delete_many({"erase_after": {"$lte": now}})).deleted_count
    return removed


async def _records(db, user: dict, now: str, until: datetime) -> int:
    """Überschreibt Nachweise und Kopien; liefert die Zahl der Kontaktanfragen ohne Konto mit derselben Adresse."""
    user_id = user["id"]
    await db.f1_lap_times.update_many({"user_id": user_id}, {"$set": {"proof_url": None, "admin_note": None}})
    await db.prize_pickups.update_many({"user_id": user_id}, {"$set": {"notes": ""}})
    await db.moderation_items.update_many({"user_id": user_id}, {"$set": {"excerpt": DELETED_TEXT}})
    await db.board_positions.update_many({"user_id": user_id}, {"$set": {"user_id": None}})
    await db.board_positions.update_many({"deputy_user_id": user_id}, {"$set": {"deputy_user_id": None}})
    # Einlass bei der Generalversammlung (#845): die Anwesenheit gehört dem Verein und bleibt - ohne Verknüpfung zum
    # Konto. Wer selbst eingelassen hat, bleibt als Vorgang stehen, aber ohne Namen.
    await db.meeting_admissions.update_many({"user_id": user_id}, {"$set": {"user_id": None}})
    await db.meeting_admissions.update_many({"by": user_id}, {"$set": {"by": None, "by_name": GONE}})
    email = str(user.get("email") or "").strip().lower()
    bound = [{"user_id": user_id}] + ([{"email": email}] if email else [])
    await db.access_links.update_many({"$or": bound}, {"$set": {"is_active": False, "email": None, "note": None, "updated_at": now}})
    # Wer einen Zugangslink schon genutzt hat (#1036), steht nicht mehr daran - gezählt bleibt die Nutzung.
    await db.access_links.update_many({"used_by": user_id}, {"$pull": {"used_by": user_id}})
    await db.access_links.update_many({"last_used_by": user_id}, {"$set": {"last_used_by": None}})
    # Kontaktanfragen (#1029) bleiben als Vorgang des Vereins - ohne Name, Adresse, Betreff und Text. Nur angemeldet
    # geschriebene: eine Anfrage ohne Konto lässt sich nicht sicher zuordnen, denn ob die Adresse damals schon zu diesem
    # Konto gehörte, hält niemand fest. Solche bleiben unberührt und werden gezählt (Protokoll der Löschung).
    own_contacts = [row["id"] async for row in db.contact_messages.find({"user_id": user_id}, {"_id": 0, "id": 1})]
    await db.contact_messages.update_many({"user_id": user_id}, {"$set": {
        "name": GONE, "email": None, "user_id": None, "subject": DELETED_TEXT, "message": DELETED_TEXT, "anonymized_at": now,
        # Auch Notiz, Antworten und der Kontext einer Fehlermeldung (#2131) sprechen über die Person.
        "internal_note": "", "replies": [], "context": None,
        "erase_after": until}})
    if own_contacts:
        # Die Meldung an den Verein trägt Name und Text - sie geht an dessen Adresse, nicht an die der Person.
        await db.mail_jobs.delete_many({"meta.contact_id": {"$in": own_contacts}})
        # Ticket-Räume im Discord (#2252) tragen den Verlauf: sie gehen beim nächsten Lauf, die Kennungen sofort.
        from services.contact_retention import forget_ticket_rooms

        await forget_ticket_rooms(db, own_contacts)
    unlinked = await db.contact_messages.count_documents({"user_id": None, "email": email}) if email else 0
    if email:
        # Was noch in der Warteschlange steht, geht nicht mehr raus; Versandtes steht überschrieben in email_logs.
        await db.mail_jobs.delete_many({"to": email})
    # Gespeicherte Namen: am News-Beitrag, im Protokoll der Erfolge und in den Daten des Adminprotokolls.
    await db.news_posts.update_many({"author_id": user_id}, {"$set": {"author_name": GONE}})
    # Wer zuletzt geändert oder zurückgezogen hat (#2122 NW3) - ebenfalls als Name am Beitrag gespeichert.
    await db.news_posts.update_many({"updated_by": user_id}, {"$set": {"updated_by_name": GONE}})
    await db.news_posts.update_many({"withdrawn_by": user_id}, {"$set": {"withdrawn_by_name": GONE}})
    # Nachricht an alle Angemeldeten (#1372): der gespeicherte Name des Absenders.
    await db.event_messages.update_many({"actor_id": user_id}, {"$set": {"actor_name": GONE}})
    await db.achievement_events.update_many({"user_id": user_id}, {"$set": {"username": None, "user_name": GONE}})
    await db.achievement_events.update_many({"actor_id": user_id}, {"$set": {"actor_name": GONE}})
    await db.audit_logs.update_many({"$or": [{"actor_id": user_id}, {"target_id": user_id}], "data": {"$type": "object"}},
                                    {"$unset": {f"data.{key}": "" for key in AUDIT_PERSONAL_KEYS}})
    return unlinked


# Persönliche Profile (#1039): Steht eine eigene Datei im Profil einer anderen Person, hält das sie nicht fest - sie geht
# mit dem Konto, und das andere Profil verliert nur den Eintrag. Einträge des Vereins im Verzeichnis zählen nicht dazu.
PERSONAL_PLACES = (
    ("users", {}, ("avatar_url", "banner_url")),
    ("club_member_profiles", {"source": "member"}, ("photo_url", "cover_url")),
)
# Dateien, deren Löschung scheiterte (gesperrt, Rechte): die Verwaltungszeilen bleiben, der Aufräum-Job versucht es
# stündlich erneut (``retry_file_cleanups``).
PENDING = "pending_file_cleanups"
# Nacharbeit mit Grenze (#1046): je Datei ein Eintrag mit Status. ``pending`` wartet auf ``next_attempt_at``; der Abstand
# wächst von einer Stunde bis zu einem Tag. Nach ``RETRY_LIMIT`` Versuchen steht er auf ``failed`` - dann braucht es
# jemanden am Server (Rechte, Sperre), und Betrieb → Checks zeigt ihn rot, bis ein Admin „Erneut versuchen“ wählt.
PENDING_STATUS, FAILED_STATUS = "pending", "failed"
RETRY_LIMIT = 8
RETRY_BASE = timedelta(hours=1)
RETRY_MAX = timedelta(hours=24)
SOURCE_ERASURE, SOURCE_MEDIA, SOURCE_DOCUMENTS = "account_erasure", "media_library", "documents"


def _id_forms(user_id: str) -> list:
    """Die Kennung als Text und - wenn sie so aussieht - als ObjectId, damit Zeilen beider Art gefunden werden."""
    forms: list = [str(user_id)]
    if ObjectId.is_valid(str(user_id)):
        forms.append(ObjectId(str(user_id)))
    return forms


def _personal(collection: str, document: dict) -> bool:
    return any(name == collection and all(document.get(key) == value for key, value in base.items())
               for name, base, _fields in PERSONAL_PLACES)


async def _usage(db, names: set[str]) -> tuple[set[str], dict[str, list], set[str]]:
    """Wo die Dateien noch stehen (``media_audit.iter_usages``, dieselbe Liste wie die Mediathek).

    Liefert die Dateien, die außerhalb persönlicher Profile verwendet werden, je Datei die Stellen in persönlichen
    Profilen als ``(Sammlung, _id, Feld)`` und die Dateien, die eine unveränderliche Stelle zeigt (``media_audit.is_frozen``)."""
    elsewhere: set[str] = set()
    personal: dict[str, list] = {}
    frozen: set[str] = set()
    async for collection, document, field, name, text in media_audit.iter_usages(db, names):
        if media_audit.is_frozen(collection, document, field):
            frozen.add(name)
        if not _personal(collection, document):
            elsewhere.add(name)
        elif not text:
            personal.setdefault(name, []).append((collection, document["_id"], field))
    return elsewhere, personal, frozen


async def _forget_person(db, owner_id: str, names: set[str], scans: dict[str, list[dict]]) -> None:
    """Bilder in veröffentlichten Regelwerk-Fassungen bleiben, nur der Bezug zur Person fällt weg: an der Verwaltungszeile und am Eintrag der
    Bildprüfung. Datei und Fassung bleiben unverändert. Ohne Konto (Nachlauf der Mediathek) gibt es niemanden zu vergessen."""
    if not owner_id or not names:
        return
    await db.media_uploads.update_many({"filename": {"$in": sorted(names)}, "owner_id": {"$in": _id_forms(owner_id)}},
                                       {"$set": {"owner_id": None, "owner_role": None, "original_filename": None}})
    scan_ids = [scan["_id"] for name in names for scan in scans.get(name, [])]
    if scan_ids:
        await db.media_scans.update_many({"_id": {"$in": scan_ids}}, {"$set": {"owner_id": None}})


def _unlink(path: pathlib.Path) -> None:
    path.unlink(missing_ok=True)


def safe_error(exc: BaseException) -> str:
    """Die Art des Fehlers ohne Pfad und Text (#1046): Fehlerklasse und - bei Dateifehlern - der Code (``EACCES``).
    Der Dateiname kann vom Konto stammen, und der Pfad gehört nicht ins Log."""
    code = getattr(exc, "errno", None)
    if isinstance(code, int):
        return f"{exc.__class__.__name__} {errno.errorcode.get(code, str(code))}"
    return exc.__class__.__name__


_SAFE_ERROR = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,60}(?: [A-Z0-9_]{1,20})?$")
_OLD_ERRNO = re.compile(r"\[(?:Errno|WinError) (\d+)\]")


def shown_error(value) -> str:
    """Für die Anzeige: nur Fehlerklasse bzw. Code. Einträge von vor #1046 tragen den Text des Fehlers samt Pfad -
    daraus bleibt höchstens der Code; der nächste Versuch schreibt den Eintrag ohnehin neu."""
    text = str(value or "").strip()
    if _SAFE_ERROR.match(text):
        return text
    found = _OLD_ERRNO.search(text)
    if found:
        return f"OSError {errno.errorcode.get(int(found.group(1)), found.group(1))}"
    return "unbekannt"


def retry_delay(attempts: int) -> timedelta:
    """Wartezeit nach dem soundsovielten gescheiterten Versuch: 1, 2, 4 … Stunden, höchstens ``RETRY_MAX``."""
    return min(RETRY_BASE * (2 ** min(max(0, attempts - 1), 16)), RETRY_MAX)


async def _remove(db, name: str, scans: list[dict], *, documents: bool = False) -> str | None:
    """Datei, kleinere Fassungen und Quarantäne-Kopien weg; erst danach die Verwaltungszeilen. Liefert den Fehler.
    Der Ordner der Vereinsdokumente zählt nur für Dokumente - Konto und Mediathek haben dort nichts zu löschen."""
    try:
        for base in (PUBLIC_UPLOAD_DIR, UPLOAD_DIR, *((PRIVATE_DOC_DIR,) if documents else ())):
            path = base / name
            for width in VARIANT_WIDTHS:
                _unlink(variant_path(path, width))
                # Zwischendateien eines abgebrochenen Builds (``.<stem>-<breite>.<zufall>.tmp``) gehören zur Person wie die Fassung.
                for temp in variant_path(path, width).parent.glob(f".{path.stem}-{width}.*.tmp"):
                    _unlink(temp)
            _unlink(path)
            if path.suffix.lower() == ".svg":
                _unlink(path.with_suffix(".png"))  # PNG-Fassung eines SVG-Logos (#1952)
        for scan in scans:
            key = media_audit._filename_from_upload_path(str(scan.get("quarantine_key") or ""))
            if key:
                _unlink(QUARANTINE_DIR / key)
                if key.lower().endswith(".svg"):
                    _unlink((QUARANTINE_DIR / key).with_suffix(".png"))
    except OSError as exc:  # die Löschung des Kontos darf an einer gesperrten Datei nicht scheitern
        return safe_error(exc)
    if scans:
        await db.media_scans.delete_many({"_id": {"$in": [scan["_id"] for scan in scans]}})
    await db.media_uploads.delete_many({"filename": name})
    return None


async def _scans(db, owner_id: str, names: set[str]) -> dict[str, list[dict]]:
    """Die Einträge der Bildprüfung zu diesen Dateien - eine Abfrage für alle."""
    stems = {pathlib.PurePosixPath(name).stem: name for name in names}
    query = {"owner_id": {"$in": _id_forms(owner_id)}, "url": {"$regex": "|".join(re.escape(stem) for stem in sorted(stems))}}
    found: dict[str, list[dict]] = {}
    async for scan in db.media_scans.find(query, {"_id": 1, "url": 1, "quarantine_key": 1}):
        name = media_audit.canonical_name(scan.get("url"), stems)
        if name in names:
            found.setdefault(name, []).append(scan)
    return found


async def _remember(db, name: str, owner_id: str, owned: bool, error: str, source: str = SOURCE_ERASURE,
                    now: datetime | None = None) -> None:
    """Zum Nachholen vermerken: der stündliche Aufräum-Job (``retry_file_cleanups``) versucht es erneut - nach
    ``retry_delay``, bis ``RETRY_LIMIT`` erreicht ist. Ein Eintrag je Datei; ein weiterer Fehler zählt nur hoch.
    Das Log nennt weder Datei noch Pfad noch Konto (#1046) - die Datei sehen die Admins unter Betrieb → Checks."""
    current = now or now_utc()
    stamp = current.isoformat()
    fields = {"owned": owned, "last_error": error, "updated_at": stamp}
    if owner_id:  # die Mediathek kennt kein Konto - ein schon vermerktes bleibt
        fields["owner_id"] = str(owner_id)
    row = await db[PENDING].find_one_and_update(
        {"filename": name},
        {"$set": fields, "$inc": {"attempts": 1}, "$setOnInsert": {"created_at": stamp, "source": source}},
        upsert=True, return_document=ReturnDocument.AFTER, projection={"_id": 0, "attempts": 1},
    )
    attempts = int((row or {}).get("attempts") or 1)
    if attempts >= RETRY_LIMIT:
        await db[PENDING].update_one({"filename": name}, {"$set": {
            "status": FAILED_STATUS, "next_attempt_at": None, "failed_at": stamp}})
        logger.warning("[media] Dateilöschung nach %s Versuchen aufgegeben (%s) - siehe Betrieb → Checks", attempts, error)
        return
    await db[PENDING].update_one({"filename": name}, {"$set": {
        "status": PENDING_STATUS, "next_attempt_at": (current + retry_delay(attempts)).isoformat()}})
    logger.warning("[media] Dateilöschung gescheitert (%s), Versuch %s - wird nachgeholt", error, attempts)


async def remove_upload(db, name: str) -> str | None:
    """Eine Datei samt kleineren Fassungen und Verwaltungszeilen löschen - für die Mediathek (#1471), nachdem sie die
    Verweise geleert hat. Scheitert das Löschen der Datei, bleibt die Verwaltungszeile und der Aufräum-Job holt es
    nach; er prüft vorher erneut, ob die Datei inzwischen wieder verwendet wird. Liefert den Fehler."""
    error = await _remove(db, name, [])
    if error:
        await _remember(db, name, "", True, error, source=SOURCE_MEDIA)
    else:
        await db[PENDING].delete_many({"filename": name})
    return error


async def retry_document_file(db, name: str, exc: BaseException) -> None:
    """Die Datei eines gelöschten Dokuments ließ sich nicht löschen (#2125): der Aufräum-Job holt es nach und prüft vorher,
    ob sie inzwischen wieder verwendet wird."""
    await _remember(db, name, "", True, safe_error(exc), source=SOURCE_DOCUMENTS)


async def document_file_in_use(db, name: str, *, without: str | None = None) -> bool:
    """Steht die Datei an einem Dokument oder ist sie die Sponsoring-Mappe? Beide tragen den nackten Dateinamen, das findet
    keine Suche nach Upload-Adressen. ``without``: dieses Dokument nicht mitzählen."""
    query: dict = {"$or": [{"storage_key": name}, {"file_url": {"$regex": f"/{re.escape(name)}$"}}]}
    if without:
        query["id"] = {"$ne": without}
    return bool(await db.documents.find_one(query, {"_id": 1}) or await db.settings.find_one({"pdf_key": name}, {"_id": 1}))


async def _retry_document_file(db, name: str, now: datetime) -> int:
    """Nachholen für ein Dokument: dieselben Prüfungen wie beim Löschen; was inzwischen wieder gebraucht wird, bleibt."""
    needed = await document_file_in_use(db, name)
    if not needed and not (PRIVATE_DOC_DIR / name).is_file():
        # Alte Datei im öffentlichen Upload-Ordner: auch die Mediathek und Links in Texten zählen.
        needed = bool(await db.media_uploads.find_one({"filename": name}, {"_id": 1}) or await media_audit.still_referenced(db, {name}))
    if needed:
        await db[PENDING].delete_many({"filename": name})
        return 0
    error = await _remove(db, name, [], documents=True)
    if error:
        await _remember(db, name, "", True, error, source=SOURCE_DOCUMENTS, now=now)
        return 0
    await db[PENDING].delete_many({"filename": name})
    return 1


async def _clean(db, owner_id: str, owned: set[str], untracked: set[str], now: datetime | None = None) -> int:
    """Löscht, was nirgends mehr steht. Eigene Dateien: persönliche Profile anderer verlieren den Eintrag."""
    names = owned | untracked
    if not names:
        return 0
    elsewhere, personal, frozen = await _usage(db, names)
    scans = await _scans(db, owner_id, names)
    await _forget_person(db, owner_id, frozen, scans)
    removed = 0
    for name in sorted(names):
        if name in elsewhere or (name in untracked and name in personal):
            await db[PENDING].delete_many({"filename": name})
            continue
        error = await _remove(db, name, scans.get(name, []))
        if error:
            await _remember(db, name, owner_id, name in owned, error, now=now)
            continue
        for collection, row_id, field in personal.get(name, []):
            await getattr(db, collection).update_one({"_id": row_id}, {"$set": {field: None}})
        await db[PENDING].delete_many({"filename": name})
        removed += 1
    return removed


async def _own_images(db, user_id: str, urls: list[str | None]) -> int:
    """Avatar, Banner und alles, was das Konto für sich hochgeladen hat: Datei, kleinere Fassungen, eine Kopie in der
    Quarantäne der Bildprüfung und die Verwaltungszeilen. Was noch verwendet wird, bleibt.

    Eigen ist, was das Konto hochgeladen hat (#1039). Eine Datei im eigenen Profil, die einem anderen Konto oder dem
    Verein gehört, bleibt; eine ältere ohne Verwaltungszeile geht, wenn sie sonst nirgends steht. Für den Verein
    hochgeladene Dateien bleiben, zeigt sie eine veröffentlichte Regelwerk-Fassung, aber ohne Bezug zur Person (``_forget_person``)."""
    owned: set[str] = set()
    for_club: set[str] = set()
    query = {"owner_id": {"$in": _id_forms(user_id)}}
    async for row in db.media_uploads.find(query, {"_id": 0, "filename": 1, "media_scope": 1}):
        if media_audit._filename_from_upload_path(str(row.get("filename") or "")):
            (owned if row.get("media_scope") == "user" else for_club).add(row["filename"])
    profile = {uploads_inventory.upload_filename(str(url or "")) for url in urls} - {None}
    profile = {name for name in profile if media_audit._filename_from_upload_path(name)} - owned
    owners: dict[str, set[str]] = {name: set() for name in profile}
    if profile:
        async for row in db.media_uploads.find({"filename": {"$in": sorted(profile)}}, {"_id": 0, "filename": 1, "owner_id": 1}):
            if row.get("owner_id"):
                owners[row["filename"]].add(str(row["owner_id"]))
    untracked = {name for name in profile if not owners[name]}
    owned |= {name for name in profile if owners[name] == {str(user_id)}}
    removed = await _clean(db, user_id, owned, untracked)
    for_club -= owned
    if for_club:
        _elsewhere, _personal_places, frozen = await _usage(db, for_club)
        await _forget_person(db, user_id, frozen, await _scans(db, user_id, frozen) if frozen else {})
    return removed


def _due(now: datetime) -> dict:
    """Fällig ist, was nicht aufgegeben ist und dessen Zeit gekommen ist. Einträge von vor #1046 haben weder Status
    noch Zeitpunkt und sind sofort dran."""
    return {"status": {"$ne": FAILED_STATUS},
            "$or": [{"next_attempt_at": None}, {"next_attempt_at": {"$lte": now.isoformat()}}]}


async def retry_file_cleanups(db, limit: int = 200, now: datetime | None = None) -> int:
    """Der Aufräum-Job: Dateien, deren Löschung scheiterte, erneut versuchen - nur die fälligen, die ältesten zuerst.

    Idempotent: Was inzwischen wieder verwendet wird, bleibt und verliert nur den Eintrag; was schon weg ist, gilt als
    gelöscht. Ein Eintrag, der aus anderem Grund scheitert (etwa an der Datenbank), hält die übrigen nicht auf."""
    now = now or now_utc()
    removed = 0
    rows = await db[PENDING].find(_due(now), {"_id": 0, "filename": 1, "owner_id": 1, "owned": 1, "source": 1}).sort(
        "next_attempt_at", 1).to_list(limit)
    for row in rows:
        name = row.get("filename")
        if not name:
            continue
        owned, untracked = ({name}, set()) if row.get("owned") else (set(), {name})
        try:
            if row.get("source") == SOURCE_DOCUMENTS:
                removed += await _retry_document_file(db, name, now)
                continue
            removed += await _clean(db, row.get("owner_id") or "", owned, untracked, now=now)
        except Exception as exc:  # noqa: BLE001 - zählt als Versuch wie jeder andere Fehler
            logger.warning("[media] Nacharbeit einer Datei abgebrochen: %s", exc.__class__.__name__)
            try:
                await _remember(db, name, row.get("owner_id") or "", bool(row.get("owned")), safe_error(exc), now=now)
            except Exception as again:  # noqa: BLE001 - ohne Datenbank bleibt der Eintrag fällig für den nächsten Lauf
                logger.warning("[media] Versuch nicht vermerkt: %s", again.__class__.__name__)
    return removed


async def requeue_file_cleanups(db, now: datetime | None = None) -> int:
    """„Erneut versuchen“ der Admins: aufgegebene Einträge bekommen eine neue Runde, alle offenen sind sofort fällig."""
    stamp = (now or now_utc()).isoformat()
    requeued = (await db[PENDING].update_many({"status": FAILED_STATUS}, {
        "$set": {"status": PENDING_STATUS, "attempts": 0, "next_attempt_at": stamp, "requeued_at": stamp},
        "$unset": {"failed_at": ""}})).modified_count
    await db[PENDING].update_many({"status": {"$ne": FAILED_STATUS}}, {"$set": {"next_attempt_at": stamp}})
    return requeued


async def file_cleanup_counts(db) -> dict:
    return {"pending": await db[PENDING].count_documents({"status": {"$ne": FAILED_STATUS}}),
            "failed": await db[PENDING].count_documents({"status": FAILED_STATUS})}


async def file_cleanup_overview(db, limit: int = 100) -> dict:
    """Für Betrieb → Checks: Zähler und Einträge, aufgegebene zuerst. Ohne Konto - die Datei genügt zum Handeln."""
    fields = {"_id": 0, "filename": 1, "source": 1, "status": 1, "attempts": 1, "last_error": 1, "created_at": 1,
              "updated_at": 1, "next_attempt_at": 1, "failed_at": 1}
    items = await db[PENDING].find({"status": FAILED_STATUS}, fields).sort("failed_at", -1).to_list(limit)
    if len(items) < limit:
        items += await db[PENDING].find({"status": {"$ne": FAILED_STATUS}}, fields).sort(
            "next_attempt_at", 1).to_list(limit - len(items))
    for item in items:
        item["status"] = item.get("status") or PENDING_STATUS
        item["source"] = item.get("source") or SOURCE_ERASURE
        item["last_error"] = shown_error(item.get("last_error"))
    return {"counts": await file_cleanup_counts(db), "items": items, "retry_limit": RETRY_LIMIT}


async def erase_related(db, user: dict, now: str, erased_at: str | None = None) -> dict:
    """Alles außerhalb des Kontos selbst. ``user`` ist der Stand **vor** dem Überschreiben (E-Mail, Avatar, Banner).
    ``erased_at``: Zeitpunkt der Löschung, ab dem die Frist der Nachweise zählt (beim Nachzug die damalige Löschung)."""
    user_id = user["id"]
    until = erase_after(erased_at or now)
    purged = 0
    # Wunschnummer (#2034): sofort frei, Anträge und Verlauf weg - auch in Dolibarr, soweit erreichbar.
    from services import jersey_numbers

    await jersey_numbers.release_for_erasure(db, user_id)
    # Abstimmungen am Event (#2627): Die Stimmen der Person und ihrer Begleitungen gehen gleich - abgelaufene Abstimmungen
    # frieren vorher mit ihnen ein (laufende zählen danach ohne sie).
    from services.event_poll_freeze import freeze_for_account

    await freeze_for_account(db, user_id)
    for name in PURGED:
        purged += (await getattr(db, name).delete_many({"user_id": user_id})).deleted_count
    # Gesicherte Captain-Einträge der Team-Liga (#2025) gehen wie das Original in PURGED.
    from services import team_league_backup

    await team_league_backup.scrub_staff(db, user_id)
    directory_images = await _directory(db, user_id, now)
    await _applications(db, user_id, now)
    # Selbstanmeldung (#2205): Der Antrag gehört dem Co-Team, die Person fällt heraus.
    from services import league_start_rights
    from services.league_applications import erased_carried, scrub_person

    # Solo-Liga (#1629, P4): Ein offenes Startrecht der Person gilt mit dem Löschen als abgesagt - ihr Platz wird frei, nach der Regel der
    # Season rückt jemand nach (wie beim Abmelden).
    freed = await erased_carried(db, user_id)
    await scrub_person(db, user_id)
    await league_start_rights.after_erasure(db, freed)
    # Season abgesagt bzw. Absage zurückgenommen (#2745): Die Season bleibt, die Kennung der Leitung fällt heraus.
    from services import league_season_cancel

    await league_season_cancel.scrub_person(db, user_id)
    # Staffel einzeln abgesagt bzw. Absage zurückgenommen (#2766): Die Staffel bleibt, die Kennung der Leitung fällt heraus.
    from services import league_staffel_restore

    await league_staffel_restore.scrub_person(db, user_id)
    # Liga-Termine (#2194): Anträge und Termin-Historie bleiben am Spiel, die Kennung der Person fällt heraus.
    from services import league_schedule

    await league_schedule.scrub_person(db, user_id)
    # Liga-Check-in (#1652): Check-ins und Start bleiben am Spiel, die Kennung der Handelnden fällt heraus.
    from services import match_flow

    await match_flow.scrub_person(db, user_id)
    # Strafen der Liga (E.3): Der eigene Einspruch gegen eine Teamstrafe - Kennung weg, Text spätestens mit der Entscheidung.
    from services import league_sanctions

    await league_sanctions.scrub_person(db, user_id)
    # Saisonende-Moment (#1639): Der Moment bleibt Vereinsinhalt, die Kennung fällt aus Empfängern, „gesehen“ und Gerätevermerken.
    from services import league_moments

    await league_moments.scrub_person(db, user_id)
    await _registrations(db, user_id, now)
    # Getränke-Strichliste (#2616): Striche und „bezahlt“ bleiben als Zählung für die Kasse, der Name nicht.
    from services import event_tally

    await event_tally.scrub_person(db, user_id, now)
    # Dienstplan (#2635): Die Kennung fällt aus jedem Block und Abbild - ein veröffentlichter Dienst bleibt als Lücke mit Hinweis für die
    # Leitung stehen, bis sie die Änderungen veröffentlicht; als Ansprechperson fallen Kennung und Telefon aus den Bereichen.
    from services import duty_requests, duty_roster, duty_shift_wishes

    await duty_roster.scrub_person(db, user_id)
    # Änderungswünsche (Stufe 2): eigene gehen samt Grund, als Tausch-Ziel und entscheidende Leitung fällt die Kennung heraus.
    await duty_requests.scrub_person(db, user_id)
    # Schicht-Wünsche (#2718): eigene gehen samt Notiz; als einladende Leitung fällt die Kennung heraus.
    await duty_shift_wishes.scrub_person(db, user_id)
    # Live-Abstimmung (#1670): Die Antwort bleibt, die Kennung der Person dahinter fällt heraus - auch aus dem eingefrorenen Sieg.
    from services import event_polls

    await event_polls.scrub_person(db, user_id)
    unlinked_contacts = await _records(db, user, now, until)
    # Aufgelöste Teams (#2128, TM8): die Person kommt beim Wiederherstellen nicht zurück.
    from services.team_forget import forget_person
    await forget_person(db, user_id)
    # Kronen (#2501): „Onyx erreicht“ merkt sich, wer schon gemeldet wurde - über die Neuberechnung hinaus. Die Kennung fällt heraus.
    from services.crown_events import forget_person as forget_crowns
    await forget_crowns(db, user_id)
    await _retention(db, user_id, until)
    images = await _own_images(db, user_id, [user.get("avatar_url"), user.get("banner_url"), *directory_images])
    return {"purged_rows": purged, "images": images, "unlinked_contact_messages": unlinked_contacts}
