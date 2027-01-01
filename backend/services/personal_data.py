"""Je Sammlung: was beim Löschen eines Kontos passiert und wo sie in der Auskunft steht (#1029, #1030).

Das ist die Liste, an der sich Löschung (``routes/dsgvo_routes.py``, ``services/account_erasure.py``) und Auskunft
(``_user_data_export``) messen lassen. ``tests/test_personal_data_map_unit.py`` sucht alle Sammlungen im Code und
verlangt jede hier - eine neue Sammlung ohne Eintrag lässt den Test scheitern. Für Betreiber steht dasselbe in
``DATA_PROTECTION.md``.

- ``PERSONAL``: Daten über eine Person. Löschung ist eine von ``DECISIONS``; ``export`` nennt die Schlüssel in der
  Auskunft. Fehlt sie dort oder bleibt sie stehen, sagt ``note`` warum.
- ``CLUB_CONTENT``: Inhalte des Vereins (Turniere, Events, News-Entwürfe, Einstellungen …). Sie tragen höchstens die
  Kennung der Person, die sie angelegt oder bearbeitet hat; der Name wird erst beim Lesen aufgelöst und heißt nach
  der Löschung „Gelöschter User“. Sie bleiben.
- ``NO_PERSON``: Technik, Zähler und Konfiguration ohne Bezug zu einer Person.
"""
from __future__ import annotations

from typing import NamedTuple

DELETED = "gelöscht"
OVERWRITTEN = "überschrieben"
DETACHED = "gelöst"
KEPT = "bleibt"
EXPIRES = "läuft ab"
DECISIONS = (DELETED, OVERWRITTEN, DETACHED, KEPT, EXPIRES)


class Entry(NamedTuple):
    erasure: str
    export: tuple[str, ...] = ()
    note: str = ""


TOKEN = "nur ein Prüfwert (Hash) für einen Link oder eine Anmeldung - für die Person ohne Aussage"
MODERATION = "Nachweis der Moderation; die Kennung zeigt danach auf „Gelöschter User“"
# Entscheidung zu #1029: diese Nachweise bleiben nach der Kontolöschung drei Jahre (``erase_after``), dann löscht sie der
# tägliche Job (``account_erasure.purge_expired_records``). Zeilen aktiver Konten laufen nicht ab.
THREE_YEARS = "drei Jahre nach der Kontolöschung endgültig gelöscht"
SPORT = "sportliche Integrität: Ergebnisse und Tabellen bleiben, ohne Namen"

PERSONAL: dict[str, Entry] = {
    # Das Konto und der Zugang. Am Konto stehen auch die Merker des Rundgangs (#2690, services/onboarding.py): von selbst
    # zeigen, gesehen, abgeschlossen, Hinweis geschlossen - in der Auskunft unter user, beim Löschen entfernt.
    "users": Entry(OVERWRITTEN, ("user",)),
    "refresh_tokens": Entry(DELETED, note=TOKEN),
    "auth_sessions": Entry(DELETED, ("sessions",)),
    "email_verification_tokens": Entry(DELETED, note=TOKEN),
    "password_reset_tokens": Entry(DELETED, note=TOKEN),
    "mfa_login_challenges": Entry(DELETED, note="Zwischenschritt einer Anmeldung, wenige Minuten gültig"),
    "passkeys": Entry(DELETED, ("passkeys",)),
    "passkey_challenges": Entry(DELETED, note="Zwischenschritt einer Anmeldung, wenige Minuten gültig"),
    "member_card_tokens": Entry(DELETED, note=TOKEN),
    # Google Wallet (#2692): welches Konto einen Pass hat - der nächtliche Abgleich setzt ihn nach Austritt oder Löschung
    # bei Google auf inaktiv und löscht dann den Eintrag. Name und Nummer stehen nur im Pass bei Google, nicht hier.
    "google_wallet_passes": Entry(EXPIRES, note="Verweis auf den Pass in Google Wallet; nach Austritt oder Löschung beim nächsten nächtlichen Abgleich entfernt"),
    "calendar_feed_tokens": Entry(DELETED, note=TOKEN),
    "access_links": Entry(OVERWRITTEN, ("access_links",)),
    "login_attempts": Entry(EXPIRES, note="Schutz vor dem Durchprobieren von Passwörtern; nach einer Stunde gelöscht"),
    "rate_limits": Entry(EXPIRES, note="Zähler gegen zu viele Anfragen; nach höchstens einem Tag gelöscht"),
    "consent_records": Entry(KEPT, ("consent_records",), f"Nachweis, wann welcher Fassung zugestimmt wurde; {THREE_YEARS}"),
    "consent_decisions": Entry(KEPT, ("consent_decisions",), f"Nachweis einer Einwilligung gegenüber der Mitgliederverwaltung; {THREE_YEARS}"),
    # Profil, Verknüpfungen, Geräte
    "user_socials": Entry(DELETED, ("social_accounts",)),
    "platform_links": Entry(DELETED, ("platform_links",)),
    "platform_link_flows": Entry(DELETED, note="laufende Verknüpfung, wenige Minuten gültig"),
    "platform_link_sessions": Entry(EXPIRES, note="laufende Verknüpfung ohne Kennung des Kontos, nach Minuten gelöscht"),
    "mobile_push_tokens": Entry(DELETED, ("mobile_devices",)),
    # Browser-Benachrichtigungen (#1163): je Browser die Adresse beim Push-Dienst und seine Schlüssel.
    "web_push_subscriptions": Entry(DELETED, ("web_push_browsers",)),
    "mobile_client_logs": Entry(DELETED, ("mobile_client_logs",)),
    "notifications": Entry(DELETED, ("notifications",)),
    # Sammel-Mail (#1662): die gesammelten Mails (Betreff, eine Zeile, Link) und je Zeitraum ein Lauf ohne Inhalt.
    "mail_digest_items": Entry(DELETED, ("mail_digest_items",)),
    "mail_digest_runs": Entry(DELETED, note="je Zeitraum ein Merker, dass die Sammel-Mail verschickt ist - ohne Inhalt"),
    # Erinnerung am Tag vorher (#1676): je Person und Termin ein Merker, dass sie verschickt ist. Die Nachricht selbst steht unter notifications.
    "event_day_before_sent": Entry(DELETED, note="je Person und Event-Termin ein Merker, dass die Erinnerung am Vortag verschickt ist - ohne Inhalt"),
    "chat_reads": Entry(DELETED, ("chat_reads",)),
    "document_opens": Entry(DELETED, ("document_opens",)),
    # Übungsmodus für Helfer (#1685): je Konto ein Übungsturnier mit erfundenen Testspielern - keine echten Daten.
    "practice_drills": Entry(DELETED, note="Übungsturnier mit erfundenen Testspielern; nur der Fortschritt der Übung, ohne Aussage über die Person"),
    "year_review_notices": Entry(DELETED, ("year_review_notices",)),
    "feedback_receipts": Entry(DELETED, ("feedback_answered",)),
    # Freunde, Nachrichten, Moderation
    "friendships": Entry(DELETED, ("friendships",)),
    "user_blocks": Entry(DELETED, ("blocks",)),
    "direct_messages": Entry(OVERWRITTEN, ("direct_messages",)),
    "team_chat_messages": Entry(OVERWRITTEN, ("chat_messages",)),
    "match_chat_messages": Entry(OVERWRITTEN, note="steht unter chat_messages"),
    "tournament_chat_messages": Entry(OVERWRITTEN, note="steht unter chat_messages"),
    "chat_attachments": Entry(DELETED, ("chat_attachments",)),
    "user_reports": Entry(KEPT, ("moderation_reports",), f"{MODERATION}; {THREE_YEARS} (Meldungen von und über die Person)"),
    "moderation_items": Entry(OVERWRITTEN, ("moderation_items",)),
    "moderation_strikes": Entry(KEPT, ("moderation_strikes",), f"{MODERATION}; {THREE_YEARS}"),
    "moderation_sanctions": Entry(KEPT, ("moderation_sanctions",), f"{MODERATION}; {THREE_YEARS}"),
    # Strafen im Wettbewerb (E.3): gegen die Person verhängte Strafen der Liga samt eigenem Einspruch. Strafen eines Co-Teams
    # tragen keine Person.
    "competition_sanctions": Entry(KEPT, ("competition_sanctions", "competition_sanction_appeals"),
                                   f"Nachweis der Liga-Leitung; die Kennung zeigt danach auf „Gelöschter User“; {THREE_YEARS}. Der eigene "
                                   "Einspruch gegen die Strafe eines Co-Teams verliert Kennung und Text - läuft das Verfahren noch, bleibt "
                                   "der Text ohne Kennung bis zur Entscheidung"),
    "contact_messages": Entry(OVERWRITTEN, ("contact_messages",),
                              f"nur angemeldet geschriebene, spätestens {THREE_YEARS}; ohne Konto mit derselben Adresse nicht sicher "
                              "zuzuordnen - gezählt. Unabhängig vom Konto laufen erledigte und Spam nach der Frist unter Betrieb → "
                              "Alarme ab (#2131), samt Kopien der Mails"),
    "discord_tickets": Entry(DETACHED, ("discord_tickets",),
                             "Ticket-Raum im Discord (#2252): Kennungen der Person sofort weg, der Raum wird beim nächsten "
                             "Lauf gelöscht; sonst nach dem Schließen nach der Frist (Vorgabe 30 Tage)"),
    "email_logs": Entry(OVERWRITTEN, ("email_logs",)),
    "mail_jobs": Entry(DELETED, note="Warteschlange des Versands; was versandt wurde, steht unter email_logs"),
    # Erfolge, XP, Mitmachaktionen
    "user_xp": Entry(DELETED, ("xp",)),
    "xp_events": Entry(DELETED, ("xp_events",)),
    # Seit #2740 steht an jeder Vergabe auch, wofür sie kam (``context.reason``: Art, Zähler, Ziel, Zeitpunkt, bei Bedarf
    # Turnier/Liga-Staffel/Challenge/Saison/Team mit Kennung und Namen von damals, Platz, Uhrzeit, eine für die Person
    # gedachte Notiz der Verwaltung). Den Satz daraus sieht nur die Person selbst; gelöscht wird er mit der Vergabe.
    "user_achievements": Entry(DELETED, ("achievements",)),
    # Zeremonie einmal je Konto (#2450): gesehener Level-Stand, gesehene Neuberechnungen, erster Abruf.
    "ceremony_seen": Entry(DELETED, ("ceremony_seen",)),
    # Im Stand der Zähler unter ``club`` seit #2691 auch die Zahl der freigegebenen Ehrungen (Geehrt) - nur die Zahl.
    "user_achievement_stats": Entry(DELETED, ("achievement_counters",)),
    # Signale: Person, Name, Tag und Anzahl. Seit #2691 je Tag der Abruf des Kalender-Links (Kalender-Stammgast) und der
    # geöffnete Jahresrückblick (Rückblick) - nur der Tag, auch ``first_at``/``last_at`` ohne Uhrzeit (``day_only``).
    "user_signals": Entry(DELETED, ("achievement_signals",)),
    "achievement_eval_queue": Entry(DELETED, note="interne Warteschlange für die Auswertung der Erfolge; seit #2740 mit dem "
                                                  "Anlass (Kennung des Turniers, Ende des Spiels), bis die Auswertung läuft"),
    "achievement_outbox": Entry(DELETED, note="interne Warteschlange für die Meldung neuer Erfolge"),
    "achievement_events": Entry(OVERWRITTEN, ("achievement_log",)),
    "user_stickers": Entry(DELETED, ("stickers",)),
    "news_reads": Entry(DELETED, ("news_reads",)),
    "stream_watches": Entry(DELETED, ("stream_watches",)),
    "advent_openings": Entry(DELETED, ("advent_openings",)),
    "easter_finds": Entry(DELETED, ("easter_finds",)),
    "easter_progress": Entry(DELETED, ("easter_progress",)),
    "season_raffle_entries": Entry(DELETED, ("raffle_entries",)),
    "season_raffles": Entry(KEPT, note="Ziehung des Vereins; der eigene Gewinn steht unter prize_pickups"),
    "crown_state": Entry(DETACHED, note="Kronen der Rangliste, bei jeder Änderung neu berechnet; nur Kennungen. Dazu die Liste, wer „Onyx erreicht“ schon bekommen hat - beim Löschen fällt die Kennung überall heraus"),
    # Discord und Streams
    "discord_activity": Entry(DELETED, ("discord_activity",)),
    "discord_guild_active": Entry(DELETED, ("discord_activity_servers",)),
    "discord_memberships": Entry(DELETED, ("discord_memberships",)),
    # Moderations-Protokoll (#2254): Bann, Entbann, Kick, Timeout eines verknüpften Kontos auf einem Discord-Server.
    "discord_moderation_log": Entry(EXPIRES, ("discord_moderation",),
                                    "Nachweis der Discord-Moderation; zwei Jahre nach der Maßnahme gelöscht (Entscheidung vom "
                                    "07.12.2026), auch nach der Kontolöschung - die Kennung zeigt dann auf „Gelöschter User“"),
    # Aufstiegs-Meldung (#2238): vorgemerkte und gesendete Aufstiege - Kennung, Rang, Level, Zeitpunkte, ohne Text.
    # Discord über Prozesse (#1803): Auftrag an den Leader, etwa eine Direktnachricht mit Discord-Kennung und Text.
    "discord_bot_calls": Entry(EXPIRES, note="Auftrag eines Prozesses an den Leader mit dem Discord-Bot (etwa eine Direktnachricht); "
                                             "nach zehn Minuten gelöscht"),
    "discord_rank_ups": Entry(DELETED, note="Merker je neuem Löwenrang für die Aufstiegs-Meldung im Discord - Rang, Level und Zeitpunkt, ohne Text"),
    "live_streams": Entry(DELETED, note="Zustand nur, solange ein Stream läuft; die Sitzungen stehen unter stream_sessions"),
    "twitch_stream_sessions": Entry(DELETED, ("stream_sessions",)),
    "tournament_stream_announcements": Entry(DELETED, ("stream_announcements",)),
    "discord_stream_posts": Entry(KEPT, note="Beitrag im Discord zum Stream; ohne Namen, der Job beendet ihn mit dem Stream"),
    # Matchräume (#1672): je Spiel die Kanäle im Discord und die Discord-Kennungen der Spieler, die der Job hineingeholt hat.
    "discord_match_rooms": Entry(EXPIRES, note="Merker je Spiel für den Matchraum im Discord - Kanal-Kennungen und die Discord-Kennungen "
                                               "der hineingeholten Spieler; die Kennungen werden gelöscht, sobald der Job den Raum löscht "
                                               "(24 Stunden nach dem Ergebnis, einstellbar)"),
    "league_discord_posts": Entry(KEPT, note="Merker je Liga-Meldung im Discord (Spieltag, Saisonende) - nur Kennungen von Season, Staffel und Nachricht, ohne Person"),
    # Verein und Mitgliedschaft
    "memberships": Entry(OVERWRITTEN, ("membership",)),
    "membership_applications": Entry(OVERWRITTEN, ("membership_applications",)),
    "membership_invitations": Entry(DELETED, ("membership_invitations",)),
    "club_member_profiles": Entry(DETACHED, ("directory_profiles",)),
    "board_positions": Entry(DETACHED, ("board_positions",)),
    # Seit #2691 mit dem Moment des Einlasses (``admitted_at``) und dem Merker ``first`` samt Runde (Erste/r im Saal).
    "meeting_admissions": Entry(DETACHED, ("meeting_admissions", "meeting_admissions_recorded")),
    "dolibarr_links": Entry(OVERWRITTEN, ("dolibarr_links",)),
    # Wunschnummer (#2034): mit dem Konto sofort frei. Steht sie noch in Dolibarr, bleibt bis zum Löschen dort nur die
    # Mitglieds-ID ohne Konto, ohne Nummer und ohne Verlauf stehen.
    "jersey_numbers": Entry(DELETED, ("jersey_number",), "die Nummer ist sofort frei; bis sie in der Mitgliederverwaltung gelöscht "
                            "ist, bleibt nur die Mitglieds-ID ohne Konto"),
    "jersey_number_requests": Entry(DELETED, ("jersey_number_requests",)),
    "dolibarr_identities": Entry(DELETED, ("dolibarr_identities",)),
    "dolibarr_honours": Entry(DELETED, ("dolibarr_honours",)),
    "dolibarr_invoice_cache": Entry(DELETED, note="Zwischenspeicher der Rechnungen aus der Mitgliederverwaltung"),
    "dolibarr_pending": Entry(KEPT, note="Abgleich mit der Mitgliederverwaltung je Mitgliedsnummer (oder „offene Anträge nachlesen“), ohne Konto"),
    "dolibarr_participations": Entry(KEPT, note="Teilnahmen in der Mitgliederakte, je Mitgliedsnummer - Sache des Vereins"),
    "billing_orders": Entry(OVERWRITTEN, ("billing_orders",)),
    "billing_customers": Entry(DELETED, ("billing_customers",)),
    "billing_cases": Entry(KEPT, note="Buchhaltungsfall zu einem Auftrag; nur Kennungen - Belege sieben Jahre"),
    # Shop (#1703, #1731 verfeinert): personenbezogene Felder stehen in services/shop_common.PERSONAL_FIELDS.
    "shop_orders": Entry(OVERWRITTEN, ("shop_orders",), "Beträge, Positionen und Verlauf bleiben für die Buchhaltung (die "
                         "Rechnung liegt in Dolibarr); Rechnungs- und Lieferanschrift bis auf das Land überschrieben, "
                         "Sendungsnummer und Tracking-Link entfernt"),
    "shop_order_items": Entry(OVERWRITTEN, ("shop_order_items",), "Position einer Bestellung; Gamertag und gedruckte "
                              "Vereinsnummer werden entfernt, der Nachweis der Einwilligung bleibt ohne Nummer"),
    "shop_carts": Entry(DELETED, ("shop_cart",)),
    "shop_buyer_mockups": Entry(DELETED, ("shop_buyer_mockups",), "Mockup mit dem eigenen Gamertag aus der Kasse "
                                "(#1710): Bild und Zeile gelöscht (``shop_buyer_mockups.erase_for_user``)"),
    # Vereins-T-Shirt beim Erstbeitritt (#2963): Größe und Stand; die Bestellung selbst steht unter shop_orders.
    "club_shirts": Entry(DELETED, ("club_shirt",)),
    # Gamertag-Druckdateien (#1711): das PNG einer Bestellung zeigt den Namen. Testdateien der Finanzen haben kein Konto.
    "shop_gamertag_files": Entry(OVERWRITTEN, ("shop_gamertag_files",),
                                 "Druckdatei mit dem Gamertag bzw. der Vereinsnummer einer Bestellung: Adresse "
                                 "abgeschaltet und Datei gelöscht - "
                                 "braucht ein offener Printful-Auftrag sie noch, nur für ihn bis zum Abschluss (Job "
                                 "ops_retention); die Zeile bleibt ohne Konto als Nachweis (Datei war da, gelöscht am) "
                                 "- ohne Prüfsumme, Dateigröße, Textbreite und -höhe, aus denen sich Name oder "
                                 "Nummer zurückrechnen ließen (#2150)"),
    "shop_order_events": Entry(KEPT, note="Verlauf einer Bestellung als Nachweis; Kennungen, Beträge und Stände, nie "
                               "eine Anschrift. Notizen und Gründe von Finanzen (#1723) sind Freitext ohne Namen "
                               "und Anschrift (Mail-Adressen gekürzt) und bleiben als Nachweis"),
    # Druckdateien (#2069): Grunddateien gehören zum Katalog (kein Konto); eine Bestelldatei mit Gamertag zeigt den Namen.
    "shop_print_files": Entry(OVERWRITTEN, ("shop_print_files",),
                              "Druckdatei einer Bestellung mit Gamertag bzw. Vereinsnummer: Adresse abgeschaltet und "
                              "Datei gelöscht - "
                              "braucht ein offener Printful-Auftrag sie noch, nur für ihn bis zum Abschluss (Job "
                              "ops_retention); die Zeile bleibt ohne Konto als Nachweis (Datei war da, gelöscht am) - "
                              "ohne Prüfsumme, Dateigröße und Dateinamen, auch die Prüfsumme an der Bestellposition "
                              "geht (#2150). Grunddateien des Katalogs haben kein Konto"),
    # Teams, Turniere, Events, F1, Saison
    "teams": Entry(KEPT, ("teams",), "gehört dem Team; das Konto heißt in der Liste „Gelöschter User“. Das Kennzeichen Gastteam mit "
                   "Verein bzw. Schule (#1665, ``guest_team``) trägt keine Person"),
    "dissolved_teams": Entry(OVERWRITTEN, ("dissolved_teams",), "aufgelöstes Team bis zum Ende der Frist: die Person wird herausgenommen; nach der Frist bleiben nur Name und Kürzel für alte Turniere"),
    "team_members": Entry(KEPT, ("team_memberships",), "Teamhistorie und Aufstellungen; das Konto heißt „Gelöschter User“"),
    "team_invites": Entry(DELETED, ("team_invites",)),
    "team_squads": Entry(KEPT, note="Aufstellung des Teams, nur Kennungen"),
    "tournament_registrations": Entry(OVERWRITTEN, ("tournament_registrations",)),
    # Liga-Kader (#2108): die Spiel-ID, die je Season gilt, mit Zeitpunkt und Freigaben der Liga-Leitung.
    "league_rosters": Entry(DELETED, ("league_rosters",), "festgehaltene Spiel-ID je Liga-Season; Aufstellungen und "
                            "Ergebnisse bleiben ohne sie"),
    # Transfer-Anträge in der Liga (#2204): Sie gehören zur Person.
    "league_transfers": Entry(DELETED, ("league_transfers",), "Anträge auf Wechsel des Co-Teams je Liga-Season; Aufstellungen und Ergebnisse bleiben ohne sie"),
    # Regelwerk (#1646): wer für ein Co-Team welcher Fassung zugestimmt hat. Ohne Konto ohne Zweck - das Co-Team wird neu gefragt.
    "league_rule_consents": Entry(DELETED, ("league_rule_consents",), "Zustimmung zu einer Regelversion je Co-Team und Season; "
                                  "die Regelversion selbst bleibt"),
    # Selbstanmeldung (#2205): Der Antrag gehört dem Co-Team und bleibt, die Kennung der Person fällt heraus.
    "league_applications": Entry(OVERWRITTEN, ("league_applications", "league_season_cancels", "league_staffel_cancels"),
                                 "Antrag eines Co-Teams je Liga-Season mit Zustimmung; die Kennung der Person fällt heraus, der Antrag bleibt als Nachweis "
                                 "(auch der Stand vor einer Absage, ``before_cancel``, #2745). Unter league_season_cancels die Seasons (Vereinsinhalt), die "
                                 "die Person als Leitung abgesagt bzw. deren Absage sie zurückgenommen hat - dort fällt die Kennung ebenso heraus; "
                                 "unter league_staffel_cancels dasselbe für einzeln abgesagte Staffeln (``staffel_cancel``, #2766)"),
    # Liga-Termine (#2194): Verschiebungsanträge und Termin-Historie am Spiel - die Kennung fällt heraus, der Grund bleibt.
    # Liga-Check-in (#1652): wer eingecheckt, eingetragen oder gestartet hat - die Kennung fällt heraus, die Anwesenden bleiben.
    "matches_v2": Entry(KEPT, ("competition_matches", "league_appearances", "league_schedule", "league_checkin"), SPORT),
    "match_reports_v2": Entry(KEPT, ("match_reports",), f"Ergebnismeldung als Nachweis des Ergebnisses; {THREE_YEARS}"),
    "match_schedule_proposals": Entry(KEPT, ("schedule_proposals",), "Terminvereinbarung zum Match als Nachweis"),
    "match_commendations": Entry(KEPT, ("commendations_given",), "das GG gehört zum Match wie das Ergebnis"),
    "match_proof_photos": Entry(DELETED, ("match_proof_photos",), note=(
        "Ausnahme (#2360, DSGVO Art. 17 Abs. 3 lit. e): ein MOSS-Nachweis in einem laufenden Vorfall oder Verfahren bleibt ohne "
        "Kennung der Person nur für die Liga-Leitung, bis das Verfahren samt Einspruchsfrist abgeschlossen ist - dann löscht ihn "
        "der Job proof_photo_retention; die Einträge der Bildprüfung (media_scans, kind proof) gehen denselben Weg")),
    "tournament_staff_assignments": Entry(DELETED, ("tournament_staff",)),
    "league_staff": Entry(DELETED, ("league_staff",)),
    "f1_staff_assignments": Entry(DELETED, ("f1_staff",)),
    # Captain einer externen Serie (#1741, #1749): eine Aufgabe wie im Turnier-Team - geht mit dem Konto.
    "reference_series_staff": Entry(DELETED, ("reference_series_staff",)),
    # Externe Serien (#1741): Teilnahmen und Aliase hängen an Vereinsprofilen. In der Auskunft steht, was an einem eigenen
    # Profil hängt. Geht das selbst angelegte Profil mit dem Konto, wird die Teilnahme extern (Name ausgeblendet) und der
    # Alias gelöscht; an einem Eintrag des Vereins (Mitgliederverwaltung, Redaktion) bleiben beide.
    # Partner-Plattform (#1964): Namen von dort landen hier wie eingetragene (offen, Dialog „Unbekannte Namen“) - nur der
    # Name wie beim Veranstalter, keine Riot-Kennung, kein Avatar; der Abruf selbst speichert nichts in der Datenbank
    # (Zwischenspeicher nur im Speicher, ``services/partner_platforms.py``). Keine neue Sammlung.
    "reference_participants": Entry(DETACHED, ("reference_participations",),
                                    "Teilnahme an einer externen Serie über ein eigenes Vereinsprofil; Ergebnis und Tabelle "
                                    "bleiben, die Verknüpfung zum selbst angelegten Profil wird gelöst und der Name ausgeblendet"),
    # Sicherung der Team-Liga vor dem Ausbau (#2025, services/team_league_backup.py): unveränderte Kopien, darunter
    # Teilnehmer und Saison-Team. Sie folgen bei der Löschung ihrem Original.
    "team_league_backups": Entry(OVERWRITTEN, note=(
        "Sicherung der Team-Liga vor ihrem Ausbau; gesicherte Captain-Einträge und Namens-Zuordnungen auf ein eigenes "
        "Profil werden gelöscht, gesicherte Teilnahmen über ein eigenes Profil gelöst und ohne Namen - wie das "
        "Original. In der Auskunft stehen die Originale "
        "(reference_participations, reference_series_staff)")),
    "reference_aliases": Entry(DELETED, ("reference_aliases",),
                               "Name bei einem Veranstalter, der auf ein eigenes Vereinsprofil zeigt; mit dem selbst angelegten "
                               "Profil gelöscht, an einem Eintrag des Vereins bleibt er"),
    "event_registrations": Entry(OVERWRITTEN, ("event_registrations", "event_companions"),
                                 "mit Konto: Name, Adresse und Notizen beim Löschen überschrieben, die Zählung bleibt. An der Tür "
                                 "Eingetragene ohne Konto (#2127): kein Konto, also keine Auskunft und Löschung darüber - beides "
                                 "über die Turnierleitung; nach der Frist des Adminprotokolls bleibt nur die Zählung (Job ops_retention). "
                                 "Begleitpersonen mit Namen (#2615) stehen in der Anmeldung: Auskunft und Löschung über die anmeldende "
                                 "Person; eine Begleitung mit Konto bekommt ihren Eintrag in der Auskunft (event_companions) und "
                                 "verschwindet mit ihrem Konto; ohne Konto bleibt nach derselben Frist nur die Zahl. Die Kopien ihrer Einladungsmails "
                                 "(mail_jobs, email_logs) gehen beim Entfernen, nach der Frist und mit dem Event mit; der Text einer "
                                 "gesendeten Einladung wird gleich nach dem Versand geschwärzt (enthielt den Link)"),
    # Abstimmung im Event (#2612): die eigene Stimme (gewählte Antworten) je Abstimmung - mit dem Konto gelöscht.
    "event_poll_votes": Entry(DELETED, ("event_poll_votes",)),
    # Abstimmungen am Event (#2612): Frage, Antworten, Frist; bei einer Live-Abstimmung (#1670) kann eine Antwort eine Person nennen.
    "event_polls": Entry(OVERWRITTEN, ("event_poll_people",), "Abstimmung des Vereins; bei einer Live-Abstimmung fällt die "
                         "Kennung der Person aus ihrer Antwort und aus dem eingefrorenen Sieg, Antwort und Zahlen bleiben"),
    # Getränke-Strichliste (#2616): je Strich Getränk, Preis, Zeit und Weg; je Gast der Stand „bezahlt“. Wie die Anmeldung:
    # Beträge und Zählung bleiben für die Kasse des Vereins, der Name wird beim Löschen überschrieben; aufbewahrt mit dem Event.
    "event_tally_marks": Entry(OVERWRITTEN, ("event_tally_marks",),
                               "Beträge und Zählung bleiben für die Kasse des Vereins, der Name wird überschrieben"),
    "event_tally_payments": Entry(OVERWRITTEN, ("event_tally_payments",),
                                  "Beträge, Übertrag aufs Getränkekonto und Zeitpunkt bleiben für die Kasse, der Name wird überschrieben"),
    # Dienstplan für Helfer (#2635): die eigenen Dienst- und Pausenblöcke samt veröffentlichtem Abbild und „gesehen“. Als Ansprechperson
    # eines Bereichs: Kennung und freiwilliges Telefon fallen heraus, der Bereich bleibt Vereinsinhalt.
    "duty_shifts": Entry(OVERWRITTEN, ("duty_shifts",), "nie veröffentlichte Blöcke gelöscht; ein veröffentlichter Dienst bleibt ohne "
                         "Kennung als frei gewordene Lücke mit Hinweis für die Leitung stehen, bis sie die Änderungen veröffentlicht "
                         "(dann gelöscht); die Kennung fällt auch aus jedem veröffentlichten Abbild; „geleistet“ und Minuten "
                         "(Stufe 4) bleiben ohne Kennung am Block, auch nach dem nächsten Veröffentlichen; Pausen darin fallen weg"),
    "duty_rosters": Entry(OVERWRITTEN, ("duty_contacts",), "Plan des Vereins je Event (Bereiche, Aufgaben, Vorgaben); als "
                          "Ansprechperson fallen Kennung und Telefon aus jedem Bereich, auch aus dem veröffentlichten Abbild"),
    # Änderungswünsche (#2635, Stufe 2): Art, Wunsch, Grund und Antwort der Leitung; beim Tausch die Kennung der anderen Person.
    "duty_requests": Entry(OVERWRITTEN, ("duty_requests",), "eigene Wünsche samt Grund gelöscht; als Tausch-Ziel fällt die Kennung "
                           "heraus (ein offener Tausch ist erledigt), als entscheidende Leitung ebenso. Grund und Antwort fallen 30 Tage "
                           "nach dem Ende des Blocks weg, die Antwort auch aus der Glocke (Job ops_retention)"),
    # Schicht-Wünsche (#2718): je Tag die Wahl (Schicht, ganzer Tag, kann nicht) und eine Notiz; dazu, wer eingeladen hat.
    "duty_shift_wishes": Entry(DELETED, ("duty_shift_wishes",), "eigene Wünsche samt Notiz gelöscht; als einladende Leitung fällt die "
                               "Kennung heraus. Wunsch und Notiz fallen 30 Tage nach dem Tag ganz weg (Job ops_retention)"),
    "f1_lap_times": Entry(OVERWRITTEN, ("f1_lap_times",)),
    # Fast Lap vor Ort (#1585): Gäste ohne Konto und die Liste „Am Start / Als Nächstes“.
    "f1_guests": Entry(EXPIRES, note="Anzeigename eines Gastes ohne Konto - kein Konto, also weder Auskunft noch Löschung "
                                     "darüber; nach 90 Tagen zu „Gast <Nummer>“ (Job ops_retention), die Zeiten bleiben"),
    "f1_queue": Entry(DELETED, note="Reihenfolge am Simulator während einer Fast Lap; wer gefahren ist, verlässt die Liste"),
    "prize_pickups": Entry(OVERWRITTEN, ("prize_pickups",)),
    "season_points": Entry(KEPT, ("season_points",), SPORT),
    "season_standings": Entry(KEPT, ("season_standings",), SPORT),
    "season_rank_snapshots": Entry(DELETED, ("season_rank_history",)),
    # Bilder und Uploads
    "media_uploads": Entry(DELETED, ("uploads",), "Bilder in veröffentlichten Regelwerk-Fassungen bleiben ohne Bezug zur Person (#2230)"),
    "media_scans": Entry(DELETED, note="Prüfvermerk der Bildprüfung zu den eigenen Uploads (stehen unter uploads)"),
    "pending_file_cleanups": Entry(DELETED, note="Merkliste für Dateien, deren Löschung nachgeholt wird (#1046): Datei, "
                                                 "Kennung des gelöschten Kontos, Status, Fehlerart ohne Pfad - weg, "
                                                 "sobald die Datei weg ist"),
    "upload_events": Entry(EXPIRES, ("upload_events",), "Protokoll der Uploads mit IP-Adresse; nach 60 Tagen gelöscht"),
    "gallery_submissions": Entry(DELETED, ("gallery_submissions",)),
    "gallery_submission_quota": Entry(DELETED, note="Zähler, wie viele Fotos je Album eingesandt wurden"),
    "gallery_album_notices": Entry(DELETED, note="Merker, dass schon über neue Fotos benachrichtigt wurde"),
    "gallery_photos": Entry(OVERWRITTEN, note="Foto des Vereins; „Foto: Name“ wird entfernt, die Einsendung steht unter gallery_submissions"),
    # Protokolle
    "audit_logs": Entry(OVERWRITTEN, ("audit_trail",)),
    # Nachricht an alle Angemeldeten (#1372): Absender und Text; die Empfänger nur als Zahl. Bei der Kontolöschung wird der
    # gespeicherte Name des Absenders überschrieben; nach der Frist des Adminprotokolls gelöscht (``ops_alerts.purge_old_logs``).
    "event_messages": Entry(OVERWRITTEN, ("event_messages_sent",), "Nachricht der Turnierleitung an alle Angemeldeten eines "
                            "Events; Name des Absenders überschrieben, gelöscht nach der Frist des Adminprotokolls"),
    "news_posts": Entry(OVERWRITTEN, note="Beitrag des Vereins; die gespeicherten Namen (Autor, zuletzt geändert, zurückgezogen) werden überschrieben"),
}

CLUB_CONTENT = frozenset({
    "achievement_groups", "achievements", "advent_doors", "app_releases", "discord_guilds", "documents", "easter_eggs",
    "easter_hunts", "events", "f1_challenges", "f1_tracks", "gallery_albums", "game_servers", "helper_calls",
    "member_benefits", "references", "seasons", "settings", "site_banners", "stations", "sticker_packs", "stickers",
    "team_invite_links", "tournament_awards", "tournament_groups", "tournament_onsite_access", "tournament_stages",
    "tournaments",
    # Update-Notizen „Was ist neu“ (#3056): Text des Vereins, nur die Kennung, wer sie angelegt hat; „gelesen“ merkt der Browser.
    "member_updates",
    # Wochen-Aufgaben (#1669): Vorrat der Redaktion - Titel, Quelle, Ziel, Extra-XP, nur die Kennung, wer zuletzt änderte.
    # Die Gutschriften stehen bei den Daten zur Person (``xp_events``, Quelle ``weekly_task``).
    "weekly_tasks",
    # Getränke-Strichliste (#2616): an/aus, Getränke mit Preis, abgeschlossen - die Striche stehen bei den Daten zur Person.
    "event_tallies",
    # Kassenabschluss beim Startgeld vor Ort (#2869): je Turnier und Tag Summen bar und Karte, gezähltes Bargeld, Notiz - nur die
    # Kennung, wer abgeschlossen hat. Die Zahlungen selbst stehen an den Rechnungsaufträgen (billing_orders).
    "tournament_cash_closings",
    # Vorlagen für Bereiche im Dienstplan (#2635, Stufe 2): Name, Beschreibung, Aufgaben, Farbe, Besetzung - nie Ansprechperson oder
    # Telefon; nur die Kennung, wer angelegt bzw. geändert hat.
    "duty_area_templates",
    # Turnier-Vorlagen (#1658): Name und Einstellungen eines Turniers ohne Teilnehmer, Spiele und Startgeld - nur die Kennung, wer
    # angelegt bzw. geändert hat.
    "tournament_templates",
    # Schicht-Sätze als Vorlage (#2718): Name und Schichten (Name, Beginn, Ende) - nur die Kennung, wer angelegt bzw. geändert hat.
    "duty_shift_templates",
    # Sponsoring-Bericht (#2723): je Sponsor ein Entwurf (Zeitraum, Auswahl, Beträge, persönlicher Text) und eigene Ergänzungen
    # (Tag, Event, Text) - Firmendaten wie beim Sponsor selbst; an der Person hängt nur die Kennung, wer angelegt bzw. geändert hat.
    "sponsor_reports", "sponsor_report_items",
    # Reichweite der Sponsoren (#1955): nur Tageszähler je Sponsor, Tag, Art und Quelle - keine IP, keine Kennung, kein Cookie.
    "sponsor_reach_daily",
    # Bildzeit am TV (#1955): Sekunden je Sponsor, Tag, Turnier/Event und Art - kein Gerät, keine IP, kein Cookie.
    "sponsor_airtime_daily",
    # Bestand der Strichliste (#2655): je Lagerbuchung Strich-Kennung, Getränk, Produkt, Lager, Stand - kein Name, kein Konto.
    "event_tally_stock_moves",
    # Externe Serien (#1741): Spur, Serie, Termine, Ergebnisblätter samt Revisionen (nur die Kennung, wer geändert hat)
    # und Stände. Teilnehmer und Aliase stehen bei den Daten zur Person.
    "reference_lineages", "reference_round_result_revisions", "reference_round_results", "reference_rounds",
    "reference_series", "reference_standings",
    # Original-Bilder des Veranstalters je Termin (#1933): Beleg des Ergebnisses wie das Blatt - nur die Kennung, wer
    # hochgeladen bzw. freigegeben hat. Ein ausgeblendeter Name im Ergebnis hält das Bild aus der Öffentlichkeit.
    "reference_round_originals",
    # Referenzen bündeln (#1751): was eine Bündelung angelegt und verknüpft hat, zum Zurücknehmen - nur die Kennung,
    # wer gebündelt bzw. zurückgenommen hat.
    "reference_bundles",
    # Maps je Spiel und Map-Pools je Wettbewerb (#1616) - nur die Kennung, wer angelegt bzw. gespeichert hat; dazu die
    # belegten Schreibweisen der Maps (ohne Person).
    "game_maps", "map_pools", "game_map_keys",
    # Ausrüstung je Spiel und Sperrlisten der Season (#2218) - nur die Kennung, wer angelegt bzw. gespeichert hat.
    "game_equipment", "game_equipment_categories", "loadout_bans", "loadout_allowed",
    # Liga (docs/LIGA.md, #1622): Liga, Season und Liga N - Vereinsinhalt wie Turniere, nur die Kennung, wer angelegt hat. Die Merker zu
    # „Aufstieg bestätigt“ (``start_right_notices``, F.2a) tragen in der Solo-Liga (#1629, P4) die Kennung der Person als Schlüssel
    # (``user:<id>``, wie ``player_ids`` am Endstand), aber keinen Namen. Wer eine Season abgesagt bzw. die Absage zurückgenommen hat
    # (``cancelled_by``, ``cancel_history``, #2745), fällt beim Löschen heraus und steht in der Auskunft unter league_season_cancels. Für eine
    # einzeln abgesagte Staffel (``tournaments``: ``staffel_cancel``, ``staffel_cancel_history``, #2766) ebenso, unter league_staffel_cancels.
    "leagues", "league_seasons", "league_divisions", "league_rules",
    # Saisonabschluss (F.1, #1645): der eingefrorene Endstand je Staffel - Teamnamen, Plätze, Punkte; nur die Kennung, wer
    # abgeschlossen bzw. wieder geöffnet hat. Seit F.2 (#1627) dazu je Anmeldung die eingesetzten Spieler (``sides``,
    # ``player_ids``) für die Season-Historie - wie ``player_ids`` am Meister-Eintrag in ``tournament_awards``.
    "league_final_tables",
    # Gesamtwertung über Seasons (F.5, #2215): die abgeschlossene Fassung je Zeitraum und Liga N - Co-Teams und Spieler mit Punkten je
    # Season (Kennungen wie ``player_ids`` am Endstand), dazu nur die Kennung, wer abgeschlossen bzw. wieder geöffnet hat.
    "league_overall_finals",
    # Saisonende-Moment (#1639): je Season und Co-Team der bestätigte Ausgang (Aufstieg, Abstieg, Meister) - Co-Team und Liga N; an der
    # Person hängen nur Kennungen (``player_ids``, ``responsible_ids``, ``audience_ids``, ``seen_by``, ``notified_ids``, ``told_ids``),
    # wie ``audience_ids`` und ``seen_by`` an den Belohnungen in ``tournament_awards``.
    "league_moments",
    # Shop-Katalog (#1703): Produkte, Varianten, Druckdateien, Designs (#1708) und die Printful-Zuordnung - nur die
    # Kennung, wer angelegt bzw. geändert hat.
    "shop_products", "shop_variants", "shop_designs", "shop_design_profiles", "shop_design_colors",
    "shop_printful_variants",
    # Frühere Fassungen des Produktaufbaus (#1707): Flächen, Angebot, Preise - nur die Kennung, wer ersetzt hat.
    "shop_product_versions",
    # Druckvorlagen von Printful (#2069): Maße und Vorlagenbilder je Printful-Produkt - ohne Person.
    "shop_print_templates",
    # Testentwürfe an Printful (#2062): Vereinsadresse, Druckdateien, Antwort von Printful - nur die Kennung, wer
    # gesendet bzw. gelöscht hat; nie ein Gamertag als Text (die Testdatei mit Namen hängt an shop_print_files).
    "shop_test_drafts",
    # Mockups und Galerie (#1710): Aufträge je Produkt, Farbe und Ansicht und die Bilder dazu (Mockups mit dem
    # Beispielnamen, nie einem echten Gamertag; eigene Fotos mit Alt-Text) - nur die Kennung, wer angelegt hat.
    "shop_mockup_jobs", "shop_product_images",
    # Hinweis der Turnierleitung (#1166): Text, Ziel, Zeitraum und Zahlen - nur die Kennung, wer geschrieben bzw. entfernt
    # hat; Banner und TV zeigen nie eine Person.
    "tournament_notices",
    # Betrieb (#2447): Fehlergruppen, Zustände der Auto-Checks und Alarme tragen nach dem Quittieren nur die Kennung, wer
    # quittiert bzw. gelöst hat (``acknowledged_by``, ``resolved_by``); der Name kommt erst beim Lesen. Fehlergruppen aus
    # Server, Website und App (#1657) speichern sonst nur Fehlerart, Code-Stellen, Seite als Vorlage, Version und Anzahl -
    # nie den Meldungstext (``services/ops_error_scrub.py``); Frist unter Betrieb → Alarme, Vorgabe 30 Tage.
    "ops_alert_log", "ops_check_episodes", "ops_errors",
})

NO_PERSON = frozenset({
    "advent_views", "badges", "cms_nav", "cms_pages", "competition_write_usage", "consent_text_versions", "discord_guild_stats",
    "discord_welcomes", "dolibarr_public", "dolibarr_webhook_events", "email_templates", "event_message_gates", "feedback_entries",
    "games", "mastodon_apps",
    # Schreibpause fürs Backup (#1009): ein Dokument mit Lease, Grund und Rechnername - keine Person.
    "ops_maintenance",
    "meeting_admission_counts", "mutation_locks",
    # Leader-Sperre (#1803): Sperrname, zufälliges Token, Ablauf - keine Person.
    "leader_leases",
    # Wochen-Aufgaben (#1669): je Woche die Abschrift der drei gezogenen Aufgaben - keine Person.
    "weekly_task_weeks",
    # Änderungsstrom über Prozesse hinweg (#1803): gedeckelte Sammlung mit Ereignissen für die Zwischenspeicher - nur
    # Ressourcenname, Pfad und bei privaten Ressourcen interne Nutzerkennungen als Ziel, nie Inhalte; der Datenbankdeckel
    # überschreibt alte Einträge von selbst (Minuten) - kein eigener Personenbestand.
    "change_event_log",
    # Discord-Vormerkungen über Prozesse (#1803): Art der Einbettung oder Turnier-ID - keine Person, nach einem Tag weg.
    "discord_refresh_marks",
    "ops_alert_state", "ops_check_runs",
    "ops_slow_requests", "ops_vitals", "partners", "schema_migration_lock", "schema_migrations", "site_banner_stats",
    "sponsors", "sticker_builtin_packs", "user_badges", "youtube_videos",
    # Claims des Printful-Adapters (#1705) vor dem Anlegen eines Entwurfs und vor dem Bestätigen: external_id,
    # Idempotenzschlüssel, Auftragsnummer, Stand - keine Person.
    "shop_printful_drafts", "shop_printful_confirmations",
    # Zwischenstand des Printful-Katalogs für die Produktsuche (#2069): Namen, Marken, Kategorien - keine Person.
    "shop_printful_catalog",
    # Spamschutz (#2067): Zähler je Stunde, Formular, Ergebnis und Grund - ohne Inhalt, Adresse oder IP (90 Tage) - und
    # der Hash eines benutzten Formular-Tokens mit der Zahl der Versuche (läuft mit dem Token ab).
    "spam_guard_stats", "spam_guard_tokens",
    # Statistik der Verwaltung (#3090): Tageswerte je Quelle und Kennzahl (Verfügbarkeit je Dienst, Klicks und Impressionen
    # aus der Search Console) und der Stand je Quelle mit den häufigsten Suchbegriffen, die Google schon anonymisiert -
    # keine Person, keine Kennung.
    "stats_daily", "stats_source_status",
})
