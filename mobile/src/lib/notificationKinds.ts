// Arten der Benachrichtigungen in Worten (#1296): die Glocke zeigte Rohwerte wie „TOURNAMENT_UPDATE“. Jede Art, die
// der Server anlegt (create_user_notification, Vorlagen in notification_preferences.py), hat hier ein kurzes Wort;
// Unbekanntes fällt auf das Thema (meta.category) oder den Anfang des Schlüssels zurück - nie auf den Rohwert.

const KIND_LABELS: Record<string, string> = {
  achievement: "Erfolg",
  achievement_revoked: "Erfolg entzogen",
  achievement_recap: "Wochenrückblick",
  level: "Level",
  prestige: "Prestige",
  direct_message: "Nachricht",
  team_chat_message: "Team-Chat",
  tournament_chat_message: "Turnier-Chat",
  match_chat_message: "Match-Chat",
  team_chat_mention: "Erwähnung",
  tournament_chat_mention: "Erwähnung",
  match_chat_mention: "Erwähnung",
  news_mention: "Erwähnung",
  // News nur für die App (#1532, #2542).
  news_app: "News",
  friend_request: "Freundschaftsanfrage",
  friend_accept: "Neue Freundschaft",
  team_invite: "Team-Einladung",
  team_invite_accepted: "Team-Beitritt",
  team_role_changed: "Team-Rolle",
  team_leader_transferred: "Team-Leitung",
  // Wer kommt und geht, und was mit dem Team passiert (#2128, TM5, TM8, TM10; Nachzug #2173).
  team_invite_declined: "Einladung abgelehnt",
  team_member_removed: "Aus dem Team entfernt",
  team_member_left: "Team verlassen",
  team_dissolved: "Team aufgelöst",
  team_restored: "Team wiederhergestellt",
  team_join_code_renewed: "Neuer Beitrittscode",
  team_presence_nudge: "Spieltag",
  match_reminder: "Match-Erinnerung",
  // Liga-Spieltag und Belohnungen (#2173, docs/LIGA.md D.2-D.4, E.4, F.4).
  match_call: "Aufruf",
  match_schedule: "Termin",
  league_reward: "Belohnung",
  league_broadcast: "Liga-Leitung",
  match_result: "Ergebnis",
  match_station: "Station",
  score_reported: "Ergebnis gemeldet",
  dispute_opened: "Einspruch",
  dispute_resolved: "Einspruch geklärt",
  tournament_checkin: "Check-in",
  checkin_opens_soon: "Check-in",
  checkin_reminder: "Check-in",
  checkin_closes_soon: "Check-in",
  registration_received: "Anmeldung eingegangen",
  registration_approved: "Anmeldung bestätigt",
  registration_rejected: "Anmeldung abgelehnt",
  tournament_update: "Turnier geändert",
  tournament_updates: "Turnier geändert",
  tournament_finished: "Turnier beendet",
  // Hinweis der Turnierleitung (#1166, #2393): ein Satz an alle im Turnier oder Event - wie die Überschrift im Web.
  tournament_notice: "Hinweis der Turnierleitung",
  feedback_request: "Rückmeldung",
  prize_pending: "Gewinn",
  prize_ready: "Gewinn abholbereit",
  prize_picked_up: "Gewinn abgeholt",
  prize_expired: "Gewinn verfallen",
  f1_prize: "Gewinn",
  f1_prize_reminder: "Gewinn",
  membership_invited: "Einladung",
  membership_activated: "Mitgliedschaft",
  membership_deactivated: "Mitgliedschaft",
  membership_blocked: "Mitgliedschaft",
  membership_approve: "Mitgliedschaft",
  membership_reject: "Mitgliedschaft",
  // Pflicht-Meldungen (#2125): Rechte und Entscheidungen über die Mitgliedschaft - kein Thema zum Abbestellen.
  rights_change: "Rechte geändert",
  membership_decision: "Mitgliedschaft entschieden",
  access_link_invite: "Einladung",
  ballot_open: "Abstimmung",
  // Erinnerung vor Fristende einer Event-Abstimmung (#2618): Ziel ist die Event-Seite (`/events/<slug>`) mit den Abstimmungen.
  event_poll_reminder: "Abstimmung",
  // Erinnerung am Tag vorher (#1676): Beginn, Packliste und Anfahrt - Ziel ist die Event-Seite.
  event_day_before: "Event-Erinnerung",
  crown_gained: "Krone",
  crown_lost: "Krone",
  crown_changed: "Krone",
  // „Onyx erreicht“ (#2501, #2506): die höchste Krone - Kanal lion_achievements, Ziel /achievements.
  crown_onyx: "Krone",
  moderation: "Moderation",
  invoice_ready: "Rechnung",
  tally_summary: "Getränke",
  // Vereinsshop (#1722): eigene Bestellung, Zahlungserinnerung, Fälle für Finanzen.
  shop_order: "Shop",
  shop_payment_reminder: "Zahlung",
  shop_finance: "Shop",
  // Neue Turniere (#3298): „Anmeldung offen“ für ein gewähltes Spiel - Ziel /tournaments/<slug> bzw. /fastlap/<slug>.
  tournament_opening: "Neues Turnier",
  helper_call: "Helfer gesucht",
  helper_reminder: "Helferdienst",
  shift: "Helferdienst",
  // Dienstplan (#2635): veröffentlicht, geändert, entfällt (auch bei Absage) und „gilt wieder“ - eine Art, Ziel /dienst/<event>.
  duty_roster: "Dienstplan",
  year_review: "Jahresrückblick",
  birthday_greeting: "Geburtstag",
  news_member: "Vereins-News",
  news_board: "Vereins-News",
  event_member: "Vereins-Event",
  event_board: "Vereins-Event",
  // Die eigene Event-Anmeldung (#2127): angemeldet, Warteliste, nachgerückt, storniert.
  event_registration: "Event-Anmeldung",
  gallery_event: "Fotos",
  gallery_member: "Fotos",
  gallery_submission: "Eingesandte Fotos",
  newsletter_news: "News",
  newsletter_event: "Event",
  admin_push_test: "Test",
  // Sammelmeldung nach der Ruhezeit (#2444, Web #1206): „In der Nacht: 4 Meldungen“ - die Meldungen selbst liegen in der Glocke.
  quiet_digest: "Ruhezeit",
  general: "Hinweis",
};

/** Themen der Einstellungen (notification_preferences.py) - wenn die Art selbst unbekannt ist. */
const CATEGORY_LABELS: Record<string, string> = {
  match_reminders: "Match",
  tournament_updates: "Turnier",
  prize_updates: "Gewinn",
  achievements: "Erfolg",
  billing_updates: "Rechnung",
  membership_updates: "Mitgliedschaft",
  birthday_greetings: "Geburtstag",
  achievement_recap: "Wochenrückblick",
  community_messages: "Nachricht",
  news_events: "News",
  club_internal: "Verein",
  helper_shifts: "Helferdienst",
  duty_roster: "Dienstplan",
  shop_orders: "Shop",
  tournament_openings: "Neues Turnier",
};

const PREFIX_LABELS: Array<[string, string]> = [
  ["tournament", "Turnier"],
  ["league", "Liga"],
  ["match", "Match"],
  ["team", "Team"],
  ["news", "News"],
  ["event", "Event"],
  ["prize", "Gewinn"],
  ["membership", "Mitgliedschaft"],
  ["achievement", "Erfolg"],
  ["friend", "Freunde"],
];

/** Die Sammelmeldung nach der Ruhezeit (#2444): Kanal `lion_club`, Ziel `/notifications` - ein Tipp öffnet die Glocke. */
export const QUIET_DIGEST_KIND = "quiet_digest";

export function isQuietDigest(item: { kind?: string | null } | null | undefined): boolean {
  return String(item?.kind || "").trim().toLowerCase() === QUIET_DIGEST_KIND;
}

/** Die Art einer Benachrichtigung in Worten - nie der Rohwert. */
export function notificationKindLabel(kind?: string | null, meta?: Record<string, unknown> | null): string {
  const key = String(kind || "").trim().toLowerCase();
  if (KIND_LABELS[key]) return KIND_LABELS[key];
  const category = String((meta && meta.category) || "").trim().toLowerCase();
  if (CATEGORY_LABELS[category]) return CATEGORY_LABELS[category];
  const prefix = PREFIX_LABELS.find(([start]) => key.startsWith(start));
  return prefix ? prefix[1] : "Hinweis";
}
