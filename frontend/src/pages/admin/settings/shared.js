// Einstellungen (#223): Konstanten und reine Helfer, die Seite und Abschnitte teilen.
import { normalizeAnalyticsPayload } from "@/lib/analyticsConfig";
import { PLATFORM_SECRET_FIELDS } from "@/lib/platformLinks";

export const MAIL_TEMPLATE_LABELS = {
  user_invite: "Einladungsmail",
  registration: "Registrierung",
  password_reset: "Passwort zurücksetzen",
  registration_received: "Anmeldung eingegangen",
  registration_approved: "Anmeldung bestätigt",
  registration_rejected: "Anmeldung abgelehnt",
  checkin_closes_soon: "Check-in endet bald",
  match_lead_10m: "Spiel in 10 Minuten",
  match_reminder: "Spiel startet jetzt",
  score_reported: "Ergebnis gemeldet",
  dispute_opened: "Dispute eröffnet",
  dispute_resolved: "Dispute entschieden",
  league_notice: "Hinweis aus der Liga",
  tournament_finished: "Turnier beendet",
  tournament_staff: "Helfer eingetragen",
  membership_activated: "Mitgliedschaft aktiviert",
  membership_deactivated: "Mitgliedschaft deaktiviert",
  membership_blocked: "Mitgliedschaft gesperrt",
  direct_message: "Direktnachricht",
  team_chat_mention: "Team-Chat-Erwähnung",
  newsletter_news: "Newsletter: News",
  newsletter_event: "Newsletter: Event",
  event_message: "Event: Nachricht an alle",
  event_registration: "Event: Stand der Anmeldung",
  event_day_before: "Event: Erinnerung am Tag vorher",
  contact_autoreply: "Kontakt-Eingangsbestätigung",
  contact_reply: "Kontakt-Antwort",
  contact_admin_notify: "Kontaktmeldung",
  test: "Testmail",
};

// Stand einer Mail in der Warteschlange (#1361) - in Kacheln, Filter, Tabelle und Karten dieselben Wörter.
export const QUEUE_STATES = ["pending", "sending", "sent", "failed", "skipped"];
export const STATUS_LABELS = {
  pending: "Wartet",
  sending: "Wird gesendet",
  sent: "Gesendet",
  failed: "Fehlgeschlagen",
  skipped: "Übersprungen",
};

// Die Warteschlange in einer Zeile (Systemstatus, #1377): „2 wartend · 1 fehlgeschlagen · 40 gesendet“ - nie die Rohwerte.
export function queueSummary(counts) {
  if (!counts) return "–";
  const n = (key) => Number(counts[key]) || 0;
  return `${n("pending")} wartend · ${n("failed")} fehlgeschlagen · ${n("sent")} gesendet`;
}

// Seit #546 ist jede Einstellung eine eigene Seite in der Menüleiste (Verbindungen, E-Mail, Auftritt,
// System) - keine zweite Reiterleiste mehr. Die Adresse sagt, welcher Teil gezeigt wird; Google und Zugang
// teilen sich die Login-Einstellungen, liegen aber in verschiedenen Gruppen.

export const SETTINGS_SECTIONS = {
  google: { tab: "auth", group: "Verbindungen", label: "Google", superOnly: true },
  zugang: { tab: "auth", group: "System", label: "Zugang", superOnly: true },
  // Spamschutz öffentlicher Formulare (#2067): Schwellen und Turnstile, wie die übrigen Sicherheitseinstellungen nur Superadmin.
  spamschutz: { tab: "spam", group: "System", label: "Spamschutz", superOnly: true },
  resend: { tab: "email", group: "Verbindungen", label: "Resend" },
  smtp: { tab: "smtp", group: "Verbindungen", label: "SMTP" },
  newsletter: { tab: "newsletter", group: "E-Mail", label: "Newsletter" },
  // Sammel-Mail (#1662): Vorgabe-Rhythmus, Uhrzeit und Wochentag - mit Vorschau.
  "sammel-mail": { tab: "digest", group: "E-Mail", label: "Sammel-Mail" },
  "mail-queue": { tab: "queue", group: "E-Mail", label: "Mail-Warteschlange" },
  branding: { tab: "brand", group: "Auftritt", label: "Branding" },
  socials: { tab: "socials", group: "Auftritt", label: "Socials" },
  seo: { tab: "seo", group: "Auftritt", label: "SEO & Analytics" },
  jahreszeiten: { tab: "seasons", group: "Auftritt", label: "Jahreszeiten" },
  status: { tab: "system", group: "System", label: "Status" },
};

export const GOOGLE_SWITCHES = [
  ["google_login_enabled", "Google-Login", "Bestehende verknüpfte Nutzer können sich mit Google anmelden."],
  ["google_registration_enabled", "Registrierung mit Google", "Neue Nutzer dürfen nach ausdrücklicher Zustimmung einen Account über Google erstellen."],
  ["google_linking_enabled", "Google nachträglich verknüpfen", "Eingeloggte Nutzer können Google mit ihrem bestehenden Konto verbinden."],
];

export const ACCESS_SWITCHES = [
  ["password_login_enabled", "E-Mail & Passwort Login", "Klassische Anmeldung mit E-Mail und Passwort."],
  ["registration_enabled", "Registrierung offen", "Neue Nutzer können selbst einen Community-Account erstellen."],
];

// Zwei-Faktor im Adminbereich (#2954): ab Werk nur empfohlen. Einschalten geht nur mit eigener bestätigter 2FA.
export const ADMIN_MFA_SWITCHES = [
  ["enforce_admin_mfa", "Zwei-Faktor im Adminbereich verlangen", "An: Verwaltung, Rechte, Löschen und Zahlungen nur mit bestätigter Zwei-Faktor-Anmeldung. Aus: Zwei-Faktor wird nur empfohlen, alles geht auch ohne."],
];

// Grenze je Netz (#1802): prüft die Eingaben der Karte sofort. Die Schranken (limit_bounds, event_window_max_hours)
// liefert der Server mit den Zugangs-Einstellungen – hier keine eigenen Zahlen; fehlen sie, prüft nur der Server.
// Gibt je Feld eine Meldung zurück; leer heißt: speicherbar.
export function validateAccessLimits(draft, { limit_bounds: bounds, event_window_max_hours: maxHours } = {}) {
  const errors = {};
  for (const [key, range] of Object.entries(bounds || {})) {
    const value = draft[key];
    if (!Number.isInteger(value) || value < range.min || value > range.max) {
      errors[key] = `Bitte eine ganze Zahl von ${range.min} bis ${range.max} angeben.`;
    }
  }
  const from = draft.event_limits_from ? new Date(draft.event_limits_from) : null;
  const until = draft.event_limits_until ? new Date(draft.event_limits_until) : null;
  if (from && Number.isNaN(from.getTime())) errors.event_limits_from = "Datum und Uhrzeit sind ungültig.";
  else if (until && Number.isNaN(until.getTime())) errors.event_limits_until = "Datum und Uhrzeit sind ungültig.";
  else if (from && !until) errors.event_limits_until = "Bitte auch das Ende angeben – oder den Beginn leeren.";
  else if (until && !from) errors.event_limits_from = "Bitte auch den Beginn angeben – oder das Ende leeren.";
  else if (from && until && until <= from) errors.event_limits_until = "Das Ende muss nach dem Beginn liegen.";
  else if (from && until && maxHours && until - from > maxHours * 3600000) {
    const span = maxHours % 24 === 0 ? `${maxHours / 24} Tage` : `${maxHours} Stunden`;
    errors.event_limits_until = `Höchstens ${span} am Stück.`;
  }
  return errors;
}
// Alte Reiter-Links (?tab=…) und Lesezeichen landen auf der passenden Seite.

export const LEGACY_TAB_REDIRECTS = {
  legal: "/admin/club", discord: "/admin/integrations/discord", twitch: "/admin/integrations/twitch",
  auth: "/admin/settings/google", email: "/admin/settings/resend", smtp: "/admin/settings/smtp", newsletter: "/admin/settings/newsletter",
  queue: "/admin/settings/mail-queue", logs: "/admin/ops?tab=events&source=email", brand: "/admin/settings/branding", socials: "/admin/settings/socials",
  seo: "/admin/settings/seo", system: "/admin/settings/status",
};

export const INDEXNOW_DEFAULT_PATHS = ["/", "/sitemap.xml", "/sitemap-news.xml", "/news", "/events", "/esports", "/tournaments", "/fastlap", "/galerie", "/members"];

export const BANNER_TEMPLATE_PRESETS = {
  custom: { title: "Eigener Hinweis", text: "", tone: "info", style: "neon", link_label: "Mehr", scope: "all" },
  live: { title: "Live-Hinweis", text: "Wir sind live - schau jetzt im Stream vorbei.", tone: "live", style: "solid", link_label: "Stream öffnen", scope: "all" },
  maintenance: { title: "Wartung", text: "Wartung aktiv - einzelne Funktionen können kurzzeitig nicht verfügbar sein.", tone: "warning", style: "minimal", link_label: "Status", scope: "all" },
  event: { title: "Event", text: "Nächstes Event steht bevor - sichere dir deinen Platz.", tone: "info", style: "neon", link_label: "Event ansehen", scope: "events" },
  registration: { title: "Anmeldung offen", text: "Anmeldung ist geöffnet - jetzt teilnehmen.", tone: "success", style: "solid", link_label: "Anmelden", scope: "tournaments" },
  discord: { title: "Discord", text: "Komm auf unseren Discord und bleib in der Community am Ball.", tone: "info", style: "minimal", link_label: "Discord öffnen", scope: "community" },
};

export const BANNER_SCOPE_OPTIONS = [
  ["all", "Ganze Website"],
  ["tournaments", "Turniere"],
  ["fastlap", "Fast Lap"],
  ["events", "Events"],
  ["news", "News"],
  ["servers", "Server"],
  ["community", "Community"],
  ["members", "Verein"],
  ["custom", "Eigener Pfad"],
];

export function defaultSocialLinks() {
  return [
    { platform: "discord", label: "Discord", url: "https://discord.com/invite/thelionsquadesports", enabled: true },
    { platform: "whatsapp", label: "WhatsApp Kanal", url: "https://whatsapp.com/channel/0029VaaWufTGU3BNG6VOxo1I", enabled: true },
    { platform: "facebook", label: "Facebook", url: "https://www.facebook.com/thelionsquadesports", enabled: true },
    { platform: "instagram", label: "Instagram", url: "https://instagram.com/thelionsquadesports", enabled: true },
    { platform: "tiktok", label: "TikTok", url: "https://www.tiktok.com/@thelionsquadesports", enabled: true },
    { platform: "youtube", label: "YouTube", url: "https://www.youtube.com/@TheLionSquadeSports", enabled: true },
    { platform: "twitch", label: "Twitch", url: "https://www.twitch.tv/the_lion_squad_esports", enabled: true },
  ];
}

export function emptyBannerForm() {
  return {
    title: "",
    text: "",
    enabled: true,
    priority: 50,
    tone: "info",
    mode: "ticker",
    speed_seconds: 22,
    style: "neon",
    position: "below_nav",
    scope: "all",
    path: "",
    audience: "all",
    link_url: "",
    link_label: "",
    starts_at: "",
    ends_at: "",
    template: "custom",
    // Wo der Banner läuft (#245): Website, App oder beides.
    channels: ["web"],
  };
}

export function bannerTickerDuration(text, configuredSpeed) {
  const saved = Number(configuredSpeed || 22);
  const automatic = Math.ceil(String(text || "").length / 3.6);
  return Math.max(8, Math.min(180, Math.max(saved, automatic)));
}

export function toDateTimeInput(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value).slice(0, 16);
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 16);
}

export function fromDateTimeInput(value) {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toISOString();
}

export function emailPayload(source) {
  const payload = { ...(source || {}) };
  if (!payload.resend_api_key) delete payload.resend_api_key;
  delete payload.resend_api_key_masked;
  return payload;
}

export function smtpPayload(source) {
  const payload = { ...(source || {}) };
  if (!payload.smtp_pass) delete payload.smtp_pass;
  delete payload.smtp_pass_masked;
  return payload;
}

// Geheimnisse gehen nur mit, wenn neu eingetippt; die „gespeichert“-Marke nie (#260 dazu: Discord, Steam).

export const BRAND_SECRET_FIELDS = [...new Set(["twitch_client_secret", ...PLATFORM_SECRET_FIELDS])];

export function brandPayload(source = {}) {
  const payload = normalizeAnalyticsPayload(source);
  for (const field of BRAND_SECRET_FIELDS) {
    if (!payload[field]) delete payload[field];
    delete payload[`${field}_masked`];
  }
  return payload;
}

export function mailTemplateLabel(job) {
  // Der Server liefert den deutschen Namen aus dem Mail-Katalog mit (#1361); eine Kennung steht nie in der Liste.
  return job?.template_label || MAIL_TEMPLATE_LABELS[job?.template_key] || "Mail";
}

// Fehler des Mailservers als Satz (#1361). Die Rohmeldung bleibt nur als Zusatz für System sichtbar.
const MAIL_ERROR_SENTENCES = [
  [/versand deaktiviert/i, "Der Mailversand war ausgeschaltet."],
  [/unterbrochen/i, "Der Versand wurde unterbrochen und neu eingereiht."],
  [/5\.1\.1|user unknown|unknown user|no such user|mailbox unavailable|does not exist|recipient address rejected|invalid recipient/i, "Postfach unbekannt – die Adresse gibt es beim Empfänger nicht."],
  [/mailbox full|over quota|quota exceeded|5\.2\.2/i, "Das Postfach des Empfängers ist voll."],
  [/spam|blocked|blacklist|blocklist|5\.7\.1/i, "Der Server des Empfängers hat die Mail abgelehnt (Spam-Schutz)."],
  [/rate limit|too many requests|\b429\b/i, "Zu viele Mails auf einmal – der Anbieter bremst gerade."],
  [/not configured/i, "Der Mailversand ist noch nicht eingerichtet – unter Verbindungen nachsehen."],
  [/api key|unauthori[sz]ed|authentication|\b535\b|username and password|benutzer oder passwort/i, "Die Anmeldung beim Mail-Anbieter hat nicht geklappt – Zugangsdaten unter Verbindungen prüfen."],
  [/timed? ?out/i, "Der Mailserver hat nicht rechtzeitig geantwortet."],
  [/connection refused|could not connect|getaddrinfo|name or service not known|network is unreachable|connection reset/i, "Der Mailserver war nicht erreichbar."],
  [/invalid.*(address|email)|not a valid email/i, "Die Adresse ist ungültig."],
];

export function mailErrorSentence(error) {
  const raw = String(error || "").trim();
  if (!raw) return "";
  const hit = MAIL_ERROR_SENTENCES.find(([pattern]) => pattern.test(raw));
  return hit ? hit[1] : "Der Versand hat nicht geklappt.";
}

/** Steht die Rohmeldung des Servers schon im Satz? Sonst zeigt die Zeile sie klein darunter. */
export function mailErrorKnown(error) {
  const raw = String(error || "").trim();
  return !raw || MAIL_ERROR_SENTENCES.some(([pattern]) => pattern.test(raw));
}

// Je Stand nur die passende Aktion (#1361): nochmal versuchen nur bei Fehlgeschlagenem - eine gesendete Mail geht nie
// ein zweites Mal hinaus. Löschen (unter „Mehr“) überall außer während des Versands, dann ist die Mail schon unterwegs.
export function queueActions(job) {
  return { retry: job?.status === "failed", remove: Boolean(job) && job.status !== "sending" };
}

/** Der Stand als Satz für die Zeile: wann gesendet, wann der nächste Versuch, woran es lag. */
export function queueDetail(job, when) {
  const time = (value) => (value ? when(value) : "");
  const error = mailErrorSentence(job?.last_error);
  switch (job?.status) {
    case "sent":
      return job.sent_at ? `Gesendet am ${time(job.sent_at)}.` : "Gesendet.";
    case "sending":
      return "Wird gerade gesendet.";
    case "failed":
      return `${error || "Der Versand hat nicht geklappt."}${job.attempts ? ` Aufgegeben nach ${job.attempts} ${job.attempts === 1 ? "Versuch" : "Versuchen"}.` : ""}`;
    case "skipped":
      return error || "Übersprungen.";
    case "pending": {
      const next = job.next_attempt_at ? `Nächster Versuch ${time(job.next_attempt_at)}.` : "Geht mit dem nächsten Lauf hinaus.";
      return error ? `${next} Zuletzt: ${error}` : next;
    }
    default:
      return "";
  }
}
