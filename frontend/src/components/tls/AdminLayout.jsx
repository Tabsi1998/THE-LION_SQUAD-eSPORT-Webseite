import { adminSecondFactorRecommended, adminWithoutSecondFactor, canUseArea, hasArea, hasDutyRoster, hasLeagueStaff, hasSeriesCaptain, mfaSetupPath, needsSecondFactor, roleLabel, showsDutyEntry } from "@/lib/permissions";
import { INTEGRATIONS, MENU_INTEGRATIONS } from "@/lib/integrations";
import { NavLink, useLocation, useNavigate, Link } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { Logo } from "@/components/tls/Logo";
import { LayoutDashboard, Trophy, Gamepad2, Users as UsersIcon, CalendarDays, Flag, Building2, Newspaper, LogOut, ExternalLink, Menu, X, Code2, Star, Crown, Gift, Image as ImageIcon, Award, Inbox, UserCheck, Medal, FolderOpen, FileText, AlertTriangle, Handshake, BellRing, Search, Server, QrCode, Activity, MessagesSquare, ChevronDown, Sticker, Smartphone, Link2, Wallet, BookOpen, Mail, Palette, Share2, LogIn, Sparkles, CalendarHeart, Egg, ScanLine, Tv, ShieldCheck, ClipboardList, ShoppingBag, Globe, Layers, Repeat, TrendingUp, MessageSquareText, CalendarClock, BarChart3, CalendarRange } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { usePublicSiteSettings } from "@/hooks/usePublicSiteSettings";
import { OfflineBar } from "@/components/tls/OfflineBar";
import { ADMIN_RECENT_MAX, readRecentAdminPages, rememberRecentAdminPage } from "@/lib/adminRecent";
import { useModalBehavior } from "@/hooks/useModalBehavior";

// Sidebar-Gruppen (#408, #512): Verein (Vereinsdaten, Vorstand, Sponsoren, Partner, Referenzen,
// Kontakt-Inbox), Mitglieder (mit Dolibarr - die Seite nennt sich Mitgliederverwaltung), Finanzen,
// eSports, Content (mit Downloads & QR), Verbindungen, System. Rechte bleiben je Eintrag wie vorher.
// Regel seit #512: Menüname = Seitentitel, jede Adresse genau einmal.
export const ADMIN_GROUPS = [
  {
    label: "Übersicht",
    items: [
      // Startseite für jeden Verwaltungsbereich - auch Finanzen (Kassier, #992); der Server prüft dasselbe (`require_dashboard`).
      { to: "/admin", label: "Dashboard", icon: LayoutDashboard, end: true, areas: ["tournaments", "leagues", "content", "club", "finance", "system"] },
      // „Mein Dienst“ (#1352): eigene Einsätze und Aufgaben - für Helfer mit Einsatz und für die Moderation ohne Verwaltung.
      { to: "/admin/dienst", label: "Mein Dienst", icon: ClipboardList, duty: true },
      // Statistik (#3090): eigene Zahlen, Sponsoren, Uptime Kuma, Search Console - nur Summen, für Verein oder System.
      { to: "/admin/statistik", label: "Statistik", icon: BarChart3, areas: ["club", "system"] },
      // Mediadaten (#1956): ein Blatt mit den Zahlen des Vereins für Sponsoren-Gespräche - nur Auskunft.
      { to: "/admin/mediadaten", label: "Mediadaten", icon: FileText, areas: ["club", "content"] },
      // Vereinsjahr (#1959): der Rückblick für die Generalversammlung - PDF, Beamer, öffentliche Seite.
      { to: "/admin/vereinsjahr", label: "Vereinsjahr", icon: CalendarRange, areas: ["club", "content"] },
      // Vorstands-Dashboard (#1694): Entwicklung über fünf Jahre, Einnahmen und Ausgaben, Jahresbericht als PDF - nur Vorstand.
      { to: "/admin/vorstand-dashboard", label: "Vorstands-Dashboard", icon: TrendingUp, areas: ["club"] },
    ],
  },
  {
    label: "Verein",
    items: [
      // Vereinsdaten sind der Reiter „Rechtliches“ der Einstellungen (Stammdaten, Dolibarr-Schalter, Rechtstexte).
      // Stammdaten und Kontakt pflegt auch der Vorstand (#2125); Rechtstexte ändert nur System.
      { to: "/admin/club", label: "Vereinsdaten", icon: Building2, areas: ["system", "club"] },
      // Über uns (#406): die Leitbild-Texte der Seite „Über den Verein“; Zahlen, Spiele, Vorstand kommen aus den Daten.
      { to: "/admin/about", label: "Über uns", icon: BookOpen, areas: ["content"] },
      { to: "/admin/board", label: "Vorstand", icon: UserCheck, areas: ["club"] },
      // Finanzen sieht die Sponsoren nur lesend - für „Bericht & Verlängerung“ (#2723); pflegen bleibt bei Inhalte.
      { to: "/admin/sponsors", label: "Sponsoren", icon: Star, areas: ["content", "finance"] },
      { to: "/admin/partners", label: "Partner", icon: Handshake, areas: ["content"] },
      { to: "/admin/references", label: "Referenzen", icon: Globe, areas: ["content"] },
      // Serien (#1741): externe Wettbewerbe über eine Saison - Spur, Saison, Regeln; Termine und Tabellen folgen.
      // Eigenes Symbol und Untertitel in der Suche (#2111, N1): drei Mal „Saison“ - Liga, Jahreswertung, Serien.
      { to: "/admin/reference-series", label: "Serien", icon: Repeat, areas: ["content"], hint: "Externe Wettbewerbe über eine Saison" },
      { to: "/admin/contact", label: "Kontakt-Inbox", icon: Inbox, areas: ["club"] },
    ],
  },
  {
    label: "Mitglieder",
    items: [
      { to: "/admin/members", label: "Mitglieder", icon: Crown, areas: ["club"] },
      // Die öffentlichen Profile sind seit #1365 nur noch der Reiter „Öffentliche Profile“ unter Mitglieder - ein
      // Wegweiser für die Suche, kein eigener Menüpunkt; die alte Adresse leitet dorthin.
      { to: "/admin/members?tab=profiles", label: "Mitglieder: Öffentliche Profile", icon: UserCheck, areas: ["club"], searchOnly: true },
      { to: "/admin/membership-applications", label: "Bewerbungen", icon: Inbox, areas: ["club"] },
      { to: "/admin/benefits", label: "Mitgliedervorteile", icon: Gift, areas: ["club"] },
      { to: "/admin/documents", label: "Dokumente", icon: FileText, areas: ["club"] },
      // Einlass bei der Generalversammlung (#845): Mitgliedskarte scannen, Anwesenheit landet in Dolibarr.
      { to: "/admin/einlass", label: "Einlass (Versammlung)", icon: ScanLine, areas: ["club"] },
      { to: "/admin/users", label: "Alle Benutzer", icon: UsersIcon, areas: ["club"] },
      // Dolibarr ist Mitgliederverwaltung, nicht Finanzen (#512) - die Rechnungen hängen nur mit dran.
      { to: "/admin/dolibarr", label: "Dolibarr", icon: Link2, areas: ["club", "system"] },
      // Die Dolibarr-Verbindung stand bis #546 in der Gruppe Verbindungen; jetzt ist sie ein Wegweiser wie die anderen Reiter.
      { to: "/admin/dolibarr?tab=connection", label: "Dolibarr: Verbindung", icon: Link2, areas: ["club", "system"], searchOnly: true },
      { to: "/admin/dolibarr?tab=features", label: "Dolibarr: Funktionen (Schalter)", icon: Link2, areas: ["club", "system"], searchOnly: true },
      { to: "/admin/dolibarr?tab=preview", label: "Dolibarr: Umstellung", icon: Link2, areas: ["club"], searchOnly: true },
      { to: "/admin/dolibarr?tab=links", label: "Dolibarr: Zuordnungen", icon: Link2, areas: ["club"], searchOnly: true },
      { to: "/admin/dolibarr?tab=policy", label: "Dolibarr: Bereiche (Vorstand → Rechte)", icon: Link2, areas: ["club", "system"], searchOnly: true },
    ],
  },
  {
    label: "Finanzen",
    items: [
      { to: "/admin/finance", label: "Finanzübersicht", icon: Wallet, areas: ["finance"] },
      // Shop (#1706): Stufe, Notschalter, Preise, Printful-Zugang - der Server prüft dasselbe (require_area("finance")).
      { to: "/admin/shop", label: "Shop", icon: ShoppingBag, areas: ["finance"] },
      // Getränke-Strichliste (#2616): die Kasse je Event - Summen, „bezahlt“, CSV. Auch für die Turnierleitung vor Ort.
      { to: "/admin/strichlisten", label: "Strichlisten", icon: Wallet, areas: ["finance", "tournaments"], hint: "Getränke-Summen je Event, bezahlt abhaken, Statistik für die Kasse" },
    ],
  },
  {
    label: "eSports",
    items: [
      // Turniere, Fast Lap, Stationen: Turnierleitung und Helfer mit Einsatz (`staff`); Moderation allein nicht. Staffeln stehen seit
      // Paket D (#2262, Nr. 192) nur unter Liga - die reine Liga-Leitung sieht „Turniere“ nicht.
      { to: "/admin/tournaments", label: "Turniere", icon: Trophy, areas: ["tournaments"], staff: true, hint: "Einzelne Turniere – K.-o., Gruppen, Jeder gegen jeden" },
      // Liga (docs/LIGA.md, #1622): Liga → Season → Liga N → Staffel; jede Staffel hat ihre Staffel-Seite (#2262).
      { to: "/admin/leagues", label: "Liga", icon: Layers, areas: ["leagues"], leagueStaff: true, hint: "Vereinsliga – Seasons, Ligen, Staffeln" },
      // Events unter eSports (#2111, F6): sie brauchen den Bereich Turniere - Content-Leute sahen sie nie, Turnierleute
      // suchten sie hier.
      { to: "/admin/events", label: "Events", icon: CalendarDays, areas: ["tournaments"], hint: "LAN, Turniertage, Programm" },
      // Dienstpläne (#2635): je Event Bereiche, Einteilung mit Uhrzeit und Pausen - auch für den Vorstand (Vereinsverwaltung). Der Plan
      // selbst wohnt am Event; hier ist der Eingang mit dem Stand aller Pläne.
      { to: "/admin/dienstplaene", label: "Dienstpläne", icon: CalendarClock, areas: ["tournaments", "club"], hint: "Helfer je Event einteilen, Pausen, veröffentlichen" },
      // Teamverwaltung (#2128, TM7): Liste mit Suche, aufgelöste Teams, Beitrittscodes.
      { to: "/admin/teams", label: "Teams", icon: UsersIcon, areas: ["tournaments", "club"], hint: "Alle Teams, aufgelöste Teams, Beitrittscodes" },
      { to: "/admin/tournament-guide", label: "Turnier-Leitfaden", icon: BookOpen, areas: ["tournaments"] },
      { to: "/admin/f1", label: "Fast Lap", icon: Flag, areas: ["tournaments"], staff: true },
      { to: "/admin/seasons", label: "Jahreswertung", icon: TrendingUp, areas: ["tournaments"], hint: "Punkte über alle Turniere eines Jahres" },
      { to: "/admin/games", label: "Spiele", icon: Gamepad2, areas: ["tournaments"] },
      { to: "/admin/stations", label: "Stationen", icon: Building2, areas: ["tournaments"], staff: true },
      // TV & Beamer (#1110): Grundwerte aller Bildschirme, Link-Baukasten und die Anzeige-Schlüssel des Turnierbaum-TVs.
      { to: "/admin/tv", label: "TV & Beamer", icon: Tv, areas: ["tournaments"] },
      { to: "/admin/game-servers", label: "Game-Server", icon: Server, areas: ["system"] },
      { to: "/admin/prizes", label: "Gewinne", icon: Award, areas: ["tournaments"] },
      // Alle Rückmeldungen auf einen Blick (#2131) - je Turnier oder Event stehen sie weiter auf dessen Seite.
      { to: "/admin/feedback", label: "Rückmeldungen", icon: MessageSquareText, areas: ["tournaments"], hint: "Zahl und Schnitt je Turnier und Event, ohne Namen" },
      { to: "/admin/penalties", label: "Strafen", icon: AlertTriangle, areas: ["tournaments"] },
    ],
  },
  {
    label: "Content",
    items: [
      { to: "/admin/news", label: "News", icon: Newspaper, areas: ["content"] },
      // Update-Notizen für Mitglieder (#3056): ein paar Sätze nach einem Update, erst nach Freigabe sichtbar.
      { to: "/admin/was-ist-neu", label: "Was ist neu", icon: Sparkles, areas: ["content"], hint: "Update-Notizen für Mitglieder" },
      // Eingesandte Fotos (#1186) gibt auch der Vorstand (Vereinsverwaltung) hier frei - ein Ort für die Freigabe.
      { to: "/admin/gallery", label: "Galerie", icon: ImageIcon, areas: ["content", "club"] },
      { to: "/admin/media", label: "Medien", icon: FolderOpen, areas: ["content"] },
      { to: "/admin/nav", label: "Navigation", icon: Code2, areas: ["content"] },
      { to: "/admin/achievements", label: "Erfolge", icon: Medal, areas: ["content"] },
      { to: "/admin/stickers", label: "Sticker", icon: Sticker, areas: ["content"] },
      { to: "/admin/advent", label: "Adventkalender", icon: CalendarHeart, areas: ["content", "club"] },
      { to: "/admin/ostern", label: "Ostereiersuche", icon: Egg, areas: ["content", "club"] },
      { to: "/admin/downloads", label: "Downloads & QR", icon: QrCode, areas: ["tournaments", "content", "club", "system"] },
    ],
  },
  {
    // Wunsch des Vorstands (24.09., #546): Verbindungen sind Menüeinträge, keine Reiter - ganz oben die
    // Übersicht mit dem Zustand aller Verbindungen, darunter je Dienst eine Seite.
    label: "Verbindungen",
    items: [
      { to: "/admin/integrations", label: "Alle Verbindungen", icon: Link2, end: true, areas: ["system"] },
      ...MENU_INTEGRATIONS.map((integration) => ({ to: integration.tab || `/admin/integrations/${integration.key}`, label: integration.label, icon: Link2, platform: integration.app || null, areas: ["system"] })),
    ],
  },
  {
    label: "E-Mail",
    items: [
      { to: "/admin/settings/newsletter", label: "Newsletter", icon: Mail, areas: ["system"] },
      { to: "/admin/settings/sammel-mail", label: "Sammel-Mail", icon: Mail, areas: ["system"] },
      { to: "/admin/settings/mail-queue", label: "Mail-Warteschlange", icon: Inbox, areas: ["system"] },
      { to: "/admin/email-templates", label: "E-Mail-Vorlagen", icon: FileText, areas: ["system"] },
    ],
  },
  {
    label: "Auftritt",
    items: [
      { to: "/admin/settings/branding", label: "Branding", icon: Palette, areas: ["system"] },
      { to: "/admin/settings/socials", label: "Socials", icon: Share2, areas: ["system"] },
      { to: "/admin/settings/seo", label: "SEO & Analytics", icon: Search, areas: ["system"] },
      { to: "/admin/settings/jahreszeiten", label: "Jahreszeiten", icon: Sparkles, areas: ["system"] },
    ],
  },
  {
    label: "System",
    items: [
      // Betrieb & Logs (#517 Teil 2): Überblick, Ereignisse aller Quellen, Fehler, Tempo, Vitals, Checks, App-Logs, Alarme.
      { to: "/admin/ops", label: "Betrieb & Logs", icon: AlertTriangle, areas: ["system"] },
      { to: "/admin/settings/status", label: "Status", icon: Activity, areas: ["system"] },
      { to: "/admin/moderation", label: "Moderation", icon: MessagesSquare, areas: ["moderation"] },
      { to: "/admin/mobile-push", label: "Push-Tests", icon: BellRing, areas: ["system"] },
      { to: "/admin/app-releases", label: "App-Versionen", icon: Smartphone, areas: ["system"] },
      { to: "/admin/settings/zugang", label: "Zugang", icon: LogIn, areas: ["system"] },
      { to: "/admin/settings/spamschutz", label: "Spamschutz", icon: ShieldCheck, areas: ["system"] },
      { to: "/admin/setup", label: "Einrichtung & FAQ", icon: BookOpen, areas: ["system"] },
    ],
  },
];

const ADMIN_SEARCH_TERMS = {
  "/admin/integrations": ["verbindungen", "alle verbindungen", "übersicht", "aktiv", "fehlt", "nicht lesbar", "schlüssel", "schluessel", "encryption", "settings_encryption_key", "verbindung weg"],
  "/admin": ["home", "start", "control"],
  "/admin/statistik": ["kennzahlen", "zahlen", "auswertung", "reichweite", "uptime", "kuma", "verfügbarkeit", "search console", "google suche", "suchbegriffe", "sponsoren-klicks", "anzeigen", "vorstand"],
  "/admin/mediadaten": ["mediadaten", "media kit", "mediakit", "sponsoren", "sponsorengespräch", "reichweite", "zahlen", "pdf", "blatt"],
  "/admin/vorstand-dashboard": ["vorstand", "jahresbericht", "hauptversammlung", "gemeinde", "förderantrag", "förderung", "entwicklung", "mitgliederentwicklung", "einnahmen", "ausgaben", "helferstunden", "pdf"],
  "/admin/vereinsjahr": ["vereinsjahr", "jahresrückblick", "rückblick", "generalversammlung", "gv", "jahreszahlen", "beamer", "pdf"],
  "/admin/dienst": ["dienst", "einsatz", "einsätze", "helfer", "aufgaben", "meine turniere"],
  "/admin/ops": ["fehler", "tempo", "langsam", "monitoring", "betrieb", "errors", "vitals", "checks", "ampel", "alarme", "logs", "ereignisse", "audit", "audit logs", "aktionen", "adminaktionen", "app-logs", "client-logs", "abstuerze", "abstürze", "versandlogs", "mail logs", "zugestellt", "bounce", "csv", "export", "aufbewahrung", "diagnose"],
  "/admin/app-releases": ["app", "apk", "release", "version", "update", "build", "lionsapp"],
  "/admin/members": ["verein", "mitgliedschaft", "beitrag", "verzeichnis", "einwilligung", "dolibarr", "mitgliedsnummer"],
  "/admin/moderation": ["moderation", "wortfilter", "sperre", "gesperrt", "meldungen", "gemeldet", "blockiert", "strikes", "chat"],
  "/admin/members?tab=profiles": ["profile", "mitgliederprofile", "spielerprofile", "vereinsspieler", "vereinsmitglieder", "mitgliederverzeichnis", "öffentliche seite"],
  "/admin/membership-applications": ["antraege", "beitritt", "join"],
  "/admin/benefits": ["vorteile", "rabatte"],
  "/admin/documents": ["dateien", "downloads"],
  "/admin/users": ["accounts", "rollen", "user"],
  "/admin/board": ["vorstand", "rollen"],
  "/admin/einlass": ["einlass", "anwesenheit", "präsenz", "praesenz", "generalversammlung", "versammlung", "scannen", "mitgliedskarte"],
  "/admin/about": ["über uns", "verein", "leitbild", "werte", "texte", "about", "gruendung", "gründung", "zweck", "gemeinnuetzig", "gemeinnützig", "zahlen", "dolibarr", "startseite", "kopf", "ein rudel"],
  "/admin/tournaments": ["bracket", "turnierbaum", "matches", "anmeldungen", "registrierungen"],
  "/admin/leagues": ["liga", "ligen", "season", "staffel", "spielwoche", "sperrzeit", "co-team", "zuständige"],
  "/admin/tournament-guide": ["leitfaden", "anleitung", "voreinstellung", "format", "check-in", "best of"],
  "/admin/f1": ["fastlap", "racing", "challenge", "challenges"],
  "/admin/seasons": ["wertung", "jahreswertung", "circuit", "saisons", "saison"],
  "/admin/games": ["spiele", "games", "maps", "modi", "spielmodi", "spiel-ids", "spieler-ids", "map-pool"],
  "/admin/stations": ["geraete", "setup", "event"],
  "/admin/tv": ["tv", "beamer", "fernseher", "display", "bildschirm", "anzeige", "turnierbaum tv", "hallen-tv", "schlüssel", "schluessel", "anzeige-schlüssel", "kontrast", "schrift", "sicherer bereich", "pixel", "wach halten", "bewegung reduzieren"],
  "/admin/game-servers": ["server", "communityserver"],
  "/admin/prizes": ["preise", "gewinn", "gewinnabholung", "abholung"],
  "/admin/feedback": ["feedback", "bewertung", "sterne", "rückmeldung"],
  "/admin/penalties": ["strafen", "fairplay"],
  "/admin/teams": ["team", "clans", "teamleitung", "co-leitung", "beitrittscode", "join-code", "aufgelöst", "wiederherstellen", "verwaist"],
  "/admin/events": ["termine", "lan", "veranstaltungen"],
  "/admin/dienstplaene": ["dienstplan", "helfer", "einteilen", "schicht", "schichten", "pause", "bereiche", "einlass", "kassa", "bar", "aufbau", "abbau"],
  "/admin/news": ["beitraege", "ankuendigungen"],
  "/admin/gallery": ["bilder", "fotos", "alben"],
  "/admin/media": ["uploads", "dateien", "bilder"],
  "/admin/email-templates": ["email", "e-mail", "vorlagen", "templates", "betreff", "mail-text", "testmail"],
  "/admin/nav": ["menue", "navigation"],
  "/admin/achievements": ["badges", "punkte", "level", "erfolge", "xp", "massenvergabe", "saison-mvp", "zeremonie", "prestige", "wochen-aufgaben"],
  "/admin/stickers": ["chat", "emoji", "fluent"],
  "/admin/was-ist-neu": ["update", "neuigkeiten", "neuerungen", "release", "version", "changelog"],
  "/admin/advent": ["advent", "adventkalender", "türchen", "tuerchen", "weihnachten", "verlosung", "gewinnspiel", "ziehung", "quiz", "kalender"],
  "/admin/ostern": ["ostern", "ostereier", "eiersuche", "eier", "osterei", "verlosung", "gewinnspiel", "ziehung", "verstecke"],
  "/admin/sponsors": ["unterstuetzer", "dolibarr", "kategorie", "stufe", "laufzeit", "ehemalige"],
  "/admin/partners": ["kooperationen", "netzwerk", "dolibarr", "kategorie"],
  "/admin/references": ["externe wettbewerbe", "platzierungen", "results"],
  "/admin/reference-series": ["serien", "ligen", "liga", "rennliga", "turnierserie", "team-liga", "saison", "spur", "punkteschema", "streichergebnisse", "tabelle"],
  "/admin/contact": ["kontakt", "inbox", "nachrichten"],
  "/admin/downloads": ["downloads", "qr", "pdf", "stationen", "turnier qr", "fastlap qr", "embed", "anzeigen"],
  "/admin/mobile-push": ["push", "notifications", "app", "push-monitoring", "testnachricht"],
  "/admin/setup": ["einrichtung", "anleitung", "anleitungen", "setup", "einrichten", "discord app", "twitch app", "google login", "resend", "smtp", "analytics", "search console", "play store", "schritt für schritt", "howto", "how to"],
  "/admin/club": ["vereinsdaten", "impressum", "datenschutz", "zvr", "anschrift", "obmann", "dolibarr", "recht", "legal", "vereinsdaten aus dolibarr"],
  "/admin/settings/google": ["login", "anmeldung", "google", "google login", "oauth", "client id", "web-client-id"],
  "/admin/settings/zugang": ["zugang", "login", "anmeldung", "registrierung", "registrierung offen", "passwort login", "passkey", "passkeys", "fingerabdruck", "zwei-faktor", "2fa"],
  "/admin/settings/spamschutz": ["spam", "spamschutz", "bot", "bots", "honeypot", "captcha", "turnstile", "cloudflare", "kontaktformular", "limit"],
  "/admin/settings/resend": ["resend", "absender", "api key", "mail", "e-mail", "versand"],
  "/admin/settings/smtp": ["smtp", "mailserver", "postausgang", "port", "tls"],
  "/admin/settings/newsletter": ["newsletter", "rundmail", "empfänger", "abo"],
  "/admin/settings/sammel-mail": ["sammel-mail", "sammelmail", "digest", "täglich", "wöchentlich", "zusammenfassung", "einzelmails"],
  "/admin/settings/mail-queue": ["mail-queue", "warteschlange", "versand", "haengt", "hängt", "failed"],
  "/admin/settings/branding": ["branding", "logo", "favicon", "farbe", "akzentfarbe", "maskottchen", "banner", "share bild", "marke", "play store", "play-store-link"],
  "/admin/settings/socials": ["socials", "instagram", "tiktok", "youtube", "facebook", "whatsapp", "discord link", "social links", "x", "twitter", "threads", "bluesky", "mastodon", "telegram", "kick", "linkedin", "steam", "kanäle", "kanaele"],
  "/admin/settings/seo": ["seo", "google analytics", "measurement id", "plausible", "analytics", "indexnow", "sitemap", "suchmaschine", "bing", "site verification", "meta"],
  "/admin/settings/status": ["systemstatus", "status", "datenbank", "scheduler", "uploads", "mail-queue", "smtp test"],
  "/admin/dolibarr?tab=connection": ["dolibarr verbindung", "api schluessel", "api schlüssel", "modus", "vorschau", "live", "schreibzugriff", "rechnungen freigeben", "steuersaetze", "steuersätze", "konditionen", "webhook", "beitrittsantraege", "beitrittsanträge", "e-mail zuordnen", "erp"],
  "/admin/dolibarr?tab=preview": ["umstellung", "vorschau", "trockenlauf", "mitgliedsarten", "konten bestätigen", "ohne konto"],
  "/admin/dolibarr?tab=links": ["zuordnungen", "konto mitglied", "verknuepfung", "verknüpfung", "loesen", "lösen"],
  "/admin/dolibarr?tab=policy": ["bereiche", "bereich", "vorstand rechte", "freigabe", "vereinsverwaltung", "obmann", "kassier"],
  "/admin/dolibarr?tab=features": ["funktionen", "schalter", "aus dolibarr", "vereinsdaten aus dolibarr", "kanaele aus dolibarr", "sponsoren aus dolibarr", "beitrittsantraege", "verzeichnis", "einwilligung", "schreibzugriff"],
  "/admin/shop": ["shop", "vereinsshop", "printful", "merch", "notschalter", "aufschlag", "shirt", "design", "druckdatei", "logo", "dpi"],
  "/admin/finance": ["finanzen", "rechnungen", "belege", "zahlungen", "prueffaelle", "erstattung", "auftraege"],
  "/admin/strichlisten": ["strichliste", "getränke", "getraenke", "kasse", "bezahlt", "bar", "silvester", "terminal", "statistik", "verbrauch", "einkauf"],
  "/admin/dolibarr": ["dolibarr", "erp", "anbindung", "mitgliederverwaltung", "schreibzugriff", "konditionen", "steuersaetze", "abgleich"],
};
for (const integration of INTEGRATIONS) {
  const path = integration.tab || `/admin/integrations/${integration.key}`;
  ADMIN_SEARCH_TERMS[path] = [...(ADMIN_SEARCH_TERMS[path] || []), integration.label.toLowerCase(), integration.key, "verbindung", "verknüpfen", "anleitung", "einrichten", "app", "client id", "secret", ...(integration.searchTerms || [])];
}

function normalizeSearch(value) {
  return String(value || "")
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[-_/]/g, " ")
    .trim();
}

function itemMatchesQuery(item, groupLabel, query) {
  if (!query) return true;
  const haystack = normalizeSearch([
    groupLabel,
    item.label,
    item.to,
    ...(ADMIN_SEARCH_TERMS[item.to] || []),
  ].join(" "));
  return haystack.includes(query);
}

// Was jemand im Menü sieht: nur seine Bereiche (#287), und die außer Moderation erst mit bestätigter
// Zwei-Faktor-Anmeldung - wie Seiten und Server (#1028); Wegweiser-Einträge (searchOnly) nur, wenn die Suche sie
// trifft. Die Turnierseiten (staff) auch für Helfer mit Einsatz - die Turnierleitung ohne Zwei-Faktor nur mit eigenem
// Einsatz (`has_staff_assignment`).
export function navGroupsFor(user, query, disabledPlatforms = []) {
  const searchQuery = normalizeSearch(query);
  const helper = Boolean(user?.has_staff_assignment) || (Boolean(user?.is_tournament_staff) && !hasArea(user, "tournaments"));
  // „Mein Dienst“ (#1352): wer einen Einsatz hat, Captain einer Serie ist (#1749) - oder nur moderiert und keine
  // Startseite der Verwaltung bekommt.
  const duty = helper || hasSeriesCaptain(user) || hasLeagueStaff(user) || hasDutyRoster(user) || showsDutyEntry(user);
  // Zuständige einer Liga (#2203): wie im Server nur mit bestätigter Zwei-Faktor-Anmeldung.
  const leagueStaff = hasLeagueStaff(user) && !needsSecondFactor(user);
  // Abgehakte Plattformen (#558) fehlen im Menü - einschalten geht unter Alle Verbindungen.
  const off = new Set(Array.isArray(disabledPlatforms) ? disabledPlatforms : []);
  return ADMIN_GROUPS.map((group) => ({
    ...group,
    items: group.items.filter((item) => {
      if (item.platform && off.has(item.platform)) return false;
      const allowed = item.duty ? duty : canUseArea(user, ...(item.areas || [])) || (item.staff && helper) || (item.leagueStaff && (leagueStaff || canUseArea(user, "leagues")));
      if (item.searchOnly && !searchQuery) return false;
      return allowed && itemMatchesQuery(item, group.label, searchQuery);
    }),
  })).filter((group) => group.items.length > 0);
}

// Darf die Person diese Verwaltungsseite öffnen (#1353)? Für Knöpfe und Aufgaben außerhalb des Menüs - die Startseite
// fragt dieselbe Liste wie das Menü: der Menüeintrag mit dem längsten passenden Pfad bestimmt die Bereiche (ohne den
// Helfer-Zugang - die Startseite ist für Bereiche). Seiten ohne eigenen Eintrag stehen in EXTRA_LINK_AREAS; was nirgends
// steht, gilt als gesperrt - lieber ein Knopf zu wenig als einer, der auf „Kein Zugriff“ führt.
const EXTRA_LINK_AREAS = { "/setup": ["system"], "/admin/settings": ["system"], "/admin/integrations": ["system"] };

export function linkAreas(to) {
  const path = String(to || "").split(/[?#]/)[0];
  let best = null;
  for (const item of ADMIN_GROUPS.flatMap((group) => group.items)) {
    if (item.duty || !item.areas) continue;
    const route = item.to.split(/[?#]/)[0];
    const covers = path === route || (!item.end && path.startsWith(`${route}/`));
    if (covers && (!best || route.length > best.route.length)) best = { route, areas: item.areas };
  }
  for (const [route, areas] of Object.entries(EXTRA_LINK_AREAS)) {
    if ((path === route || path.startsWith(`${route}/`)) && (!best || route.length > best.route.length)) best = { route, areas };
  }
  return best ? best.areas : null;
}

// „Zuletzt“ (#1291): aus den gemerkten Wegen die Menüeinträge, die die Person gerade sehen darf - neueste zuerst,
// jede Seite einmal, ohne die gerade offene Seite, höchstens fünf. Wegweiser (searchOnly) kommen nicht hinein.
export function recentNavItems(user, recentTos, currentTo, disabledPlatforms = []) {
  const visible = new Map(navGroupsFor(user, "", disabledPlatforms).flatMap((group) => group.items).map((item) => [item.to, item]));
  const seen = new Set();
  const items = [];
  for (const to of Array.isArray(recentTos) ? recentTos : []) {
    if (to === currentTo || seen.has(to) || !visible.has(to)) continue;
    seen.add(to);
    items.push(visible.get(to));
    if (items.length === ADMIN_RECENT_MAX) break;
  }
  return items;
}

export function canOpenAdminLink(user, to) {
  if (!String(to || "").startsWith("/admin") && !String(to || "").startsWith("/setup")) return true;
  const areas = linkAreas(to);
  return Boolean(areas) && canUseArea(user, ...areas);
}

// Moderatoren sehen nur diese Routen
// 34 Einträge ergaben eine 1689 Pixel hohe Liste, von der bei 1440x900 genau
// zwölf gleichzeitig sichtbar waren. Wer auf "Push-Tests" stand, sah im Menü
// nicht, wo er ist: die Liste blieb oben stehen. Gruppen lassen sich deshalb
// zuklappen, und die Gruppe der aktuellen Seite geht beim Navigieren auf.
const NAV_GROUPS_STORAGE_KEY = "tls_admin_nav_collapsed_v1";

function readCollapsedGroups() {
  try {
    const stored = JSON.parse(window.localStorage.getItem(NAV_GROUPS_STORAGE_KEY));
    return Array.isArray(stored) ? stored : null;
  } catch {
    return null;
  }
}

function writeCollapsedGroups(labels) {
  try {
    window.localStorage.setItem(NAV_GROUPS_STORAGE_KEY, JSON.stringify(labels));
  } catch {
    // Privates Fenster oder gesperrter Speicher: dann wird es eben nicht gemerkt.
  }
}

// Der längste passende Eintrag gewinnt, damit "/admin" nicht jede Unterseite
// für sich beansprucht.
function menuEntryForPath(pathname) {
  let best = null;
  for (const group of ADMIN_GROUPS) {
    for (const item of group.items) {
      if (item.searchOnly) continue;
      const hit = pathname === item.to || (!item.end && pathname.startsWith(`${item.to}/`));
      if (hit && (!best || item.to.length > best.route.length)) {
        best = { route: item.to, label: group.label };
      }
    }
  }
  return best;
}

const RECENT_GROUP = "Zuletzt";

// Menü zum aktiven Eintrag führen, ohne „Zuletzt“ anzuschneiden (#1291): steht die Gruppe da, beginnt die Liste oben
// bei ihr; nur wenn der aktive Eintrag dann nicht zu sehen ist, rückt sie nach (die Einträge halten mit scroll-margin
// Abstand zum Rand). Ragt „Zuletzt“ danach nur noch halb ins Bild, rückt die Liste die Gruppe ganz hinaus - eine
// Überschrift wird nie abgeschnitten.
export function scrollMenuToActive(nav) {
  if (!nav) return;
  const recent = nav.querySelector("[data-testid='admin-nav-recent']");
  if (recent) nav.scrollTop = 0;
  const active = nav.querySelector("[aria-current='page']");
  if (!active) return;
  active.scrollIntoView({ block: "nearest" });
  if (!recent) return;
  const top = nav.getBoundingClientRect().top;
  const box = recent.getBoundingClientRect();
  if (box.top < top && box.bottom > top) nav.scrollTop += box.bottom - top;
}

// Ab lg (1024 px) steht das Menü fest links (#1289); darunter ist es eine ausklappende Leiste.
const WIDE_QUERY = "(min-width: 1024px)";

function useWideLayout() {
  const [wide, setWide] = useState(() => typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia(WIDE_QUERY).matches);
  useEffect(() => {
    if (typeof window.matchMedia !== "function") return undefined;
    const query = window.matchMedia(WIDE_QUERY);
    const onChange = () => setWide(query.matches);
    onChange();
    query.addEventListener?.("change", onChange);
    return () => query.removeEventListener?.("change", onChange);
  }, []);
  return wide;
}

export function AdminLayout({ children }) {
  const { user, logout } = useAuth();
  const nav = useNavigate();
  const location = useLocation();
  const [openMobile, setOpenMobile] = useState(false);
  // Barrierefreiheit: die eingeklappte Leiste ist nur verschoben - ohne `inert` erreichte die Tastatur unsichtbare
  // Einträge. Offen verhält sie sich wie ein Dialog (Fokus hinein, Tab bleibt drin, Escape schließt).
  const wide = useWideLayout();
  const drawerOpen = openMobile && !wide;
  const drawerHidden = !openMobile && !wide;
  const menuButtonRef = useRef(null);
  const closeDrawer = useCallback(() => {
    setOpenMobile(false);
    menuButtonRef.current?.focus();
  }, []);
  const asideRef = useModalBehavior(drawerOpen, closeDrawer);
  const [navQuery, setNavQuery] = useState("");
  const site = usePublicSiteSettings();
  const disabledPlatforms = site?.disabled_platforms;

  const searchQuery = normalizeSearch(navQuery);

  useEffect(() => {
    setNavQuery("");
  }, [location.pathname]);

  useEffect(() => {
    if (/@|https?:\/\//i.test(navQuery)) {
      setNavQuery("");
    }
  }, [navQuery]);

  // Rechte nach Bereichen (#287): ein Eintrag erscheint, wenn die Person einen
  // seiner Bereiche hat; die Seiten der Turnierleitung auch für zugewiesene
  // Helfer (staff). Wer nichts davon hat, sieht kein Menü.
  const visibleGroups = useMemo(() => navGroupsFor(user, navQuery, disabledPlatforms), [disabledPlatforms, navQuery, user]);
  // Adminbereich ohne bestätigte Zwei-Faktor-Anmeldung (#1028): statt der Einträge, die der Server ablehnt, der Weg
  // zur Einrichtung - danach zurück auf diese Seite.
  const mfaHint = adminWithoutSecondFactor(user);
  // Nur empfohlen (#2954): derselbe Weg zur Einrichtung, aber als Hinweis - die Verwaltung bleibt offen.
  const mfaRecommended = !mfaHint && adminSecondFactorRecommended(user);

  const activeEntry = menuEntryForPath(location.pathname);
  const activeGroup = activeEntry ? activeEntry.label : null;
  const activeRoute = activeEntry ? activeEntry.route : null;

  // „Zuletzt“ (#1291): jede geöffnete Verwaltungsseite merkt sich ihren Menüpunkt (Unterseiten zählen zum Eintrag).
  const userId = user?.id;
  const [recentTos, setRecentTos] = useState(() => readRecentAdminPages(userId));
  useEffect(() => {
    const stored = readRecentAdminPages(userId);
    setRecentTos(activeRoute ? rememberRecentAdminPage(userId, activeRoute, stored) : stored);
  }, [activeRoute, userId]);
  const recentItems = useMemo(
    () => (searchQuery ? [] : recentNavItems(user, recentTos, activeRoute, disabledPlatforms)),
    [activeRoute, disabledPlatforms, recentTos, searchQuery, user],
  );
  const [collapsedGroups, setCollapsedGroups] = useState(() => {
    const stored = readCollapsedGroups();
    // Voreinstellung: alles offen. Eine Voreinstellung, die etwas wegräumt,
    // trifft genau die Leute, die das Zuklappen noch nicht kennen - und "wo
    // bin ich gerade" beantwortet ohnehin das Nachführen zum aktiven Eintrag.
    // Wer es kompakt will, klappt einmal zu; das wird gemerkt.
    return new Set(stored || []);
  });

  const toggleGroup = useCallback((label) => {
    setCollapsedGroups((current) => {
      const next = new Set(current);
      if (next.has(label)) next.delete(label);
      else next.add(label);
      writeCollapsedGroups([...next]);
      return next;
    });
  }, []);

  // Beim Seitenwechsel geht die zugehörige Gruppe auf. Zuklappen darf man sie
  // danach wieder - beim nächsten Wechsel dorthin steht sie erneut offen.
  useEffect(() => {
    if (!activeGroup) return;
    setCollapsedGroups((current) => {
      if (!current.has(activeGroup)) return current;
      const next = new Set(current);
      next.delete(activeGroup);
      writeCollapsedGroups([...next]);
      return next;
    });
  }, [activeGroup]);

  // Während einer Suche sind alle Treffer offen, sonst zählt der gemerkte Zustand.
  const groupIsOpen = (label) => Boolean(searchQuery) || !collapsedGroups.has(label);

  // Ohne das blieb die Liste beim Seitenwechsel oben stehen: man war auf
  // "Push-Tests" und sah im Menü nur die Gruppe "Übersicht".
  const navRef = useRef(null);
  useEffect(() => {
    scrollMenuToActive(navRef.current);
  }, [location.pathname, collapsedGroups, searchQuery, recentItems.length]);

  // Beim Öffnen der Leiste: Fokus auf „Zuletzt“, sonst auf den ersten Eintrag (nach useModalBehavior, das sich den
  // Menü-Knopf als Rückweg merkt).
  useEffect(() => {
    if (!drawerOpen) return undefined;
    // Einen Takt später: so gewinnt dieser Fokus sicher gegen den ersten Fokus von useModalBehavior (das Logo).
    const timer = window.setTimeout(() => {
      const nav = navRef.current;
      const target = nav?.querySelector(`[data-testid='admin-nav-group-${RECENT_GROUP}']`) || nav?.querySelector("a[href]");
      target?.focus({ preventScroll: true });
    }, 0);
    return () => window.clearTimeout(timer);
  }, [drawerOpen]);

  return (
    <div className="min-h-screen bg-[#0A0A0A] text-white flex">
      <a href="#main-content" className="tls-skip-link">Zum Inhalt springen</a>
      {/* Sidebar */}
      {/* Bis 1023 px (Handy, Tablet hochkant) klappt das Menü aus, erst ab lg steht es fest links (#1289). */}
      <aside
        ref={asideRef}
        inert={drawerHidden}
        aria-hidden={drawerHidden ? "true" : undefined}
        className={`fixed lg:sticky top-0 left-0 h-screen w-64 bg-[#0A0A0A] border-r border-white/10 z-40 transform transition-transform flex flex-col ${openMobile ? "translate-x-0" : "-translate-x-full lg:translate-x-0"}`}
      >
        <div className="p-5 border-b border-white/10 flex items-center justify-between shrink-0">
          <Logo size="sm" />
          <button className="lg:hidden p-1" onClick={() => setOpenMobile(false)} aria-label="Admin-Menü schließen">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-3 border-b border-white/10">
          <label className="relative block">
            <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-quiet" aria-hidden="true" />
            <input
              value={navQuery}
              onChange={(e) => setNavQuery(e.target.value)}
              type="search"
              name="tls-admin-navigation-search"
              autoComplete="off"
              autoCorrect="off"
              autoCapitalize="none"
              spellCheck={false}
              placeholder="Admin suchen..."
              className="w-full h-10 rounded-sm border border-white/10 bg-black/30 pl-9 pr-9 text-sm text-white placeholder:text-quiet outline-none focus:border-brand/70"
              data-testid="admin-nav-search"
            />
            {navQuery && (
              <button
                type="button"
                onClick={() => setNavQuery("")}
                className="absolute right-2 top-1/2 -translate-y-1/2 p-1 text-quiet hover:text-white"
                aria-label="Suche leeren"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </label>
        </div>

        <nav ref={navRef} className="flex-1 overflow-y-auto p-3 admin-scroll">
          {mfaHint && (
            <Link
              to={mfaSetupPath(location.pathname)}
              onClick={() => setOpenMobile(false)}
              data-testid="admin-nav-mfa-setup"
              className="mb-3 flex items-start gap-3 rounded-sm border border-warn/40 bg-warn/5 px-3 py-2.5 tls-type-small font-semibold text-warn hover:bg-warn/10"
            >
              <ShieldCheck className="w-4 h-4 shrink-0 mt-0.5" />
              <span>
                <span className="block">2FA einrichten</span>
                <span className="block tls-type-small font-normal text-white/60">Die Verwaltung öffnet sich erst mit bestätigter Zwei-Faktor-Anmeldung.</span>
              </span>
            </Link>
          )}
          {mfaRecommended && (
            <Link
              to={mfaSetupPath(location.pathname, "recommended")}
              onClick={() => setOpenMobile(false)}
              data-testid="admin-nav-mfa-recommended"
              className="mb-3 flex items-start gap-3 rounded-sm border border-white/10 bg-white/[0.03] px-3 py-2.5 tls-type-small font-semibold text-white/80 hover:bg-white/[0.06]"
            >
              <ShieldCheck className="w-4 h-4 shrink-0 mt-0.5 text-brand" />
              <span>
                <span className="block">2FA empfohlen</span>
                <span className="block tls-type-small font-normal text-white/60">Schützt dein Admin-Konto mit einem zweiten Faktor. Die Verwaltung geht auch ohne.</span>
              </span>
            </Link>
          )}
          {recentItems.length > 0 && (
            <div className="mb-3" data-testid="admin-nav-recent">
              <button
                type="button"
                onClick={() => toggleGroup(RECENT_GROUP)}
                aria-expanded={groupIsOpen(RECENT_GROUP)}
                data-testid={`admin-nav-group-${RECENT_GROUP}`}
                className="w-full flex items-center justify-between gap-2 px-3 py-1.5 tls-type-label text-quiet hover:text-white/80 transition-colors"
              >
                <span className="tls-wrap">{RECENT_GROUP}</span>
                <span className="flex items-center gap-1.5 shrink-0">
                  {!groupIsOpen(RECENT_GROUP) && <span className="tabular-nums tracking-normal text-quiet">{recentItems.length}</span>}
                  <ChevronDown className={`w-3 h-3 transition-transform ${groupIsOpen(RECENT_GROUP) ? "" : "-rotate-90"}`} />
                </span>
              </button>
              {groupIsOpen(RECENT_GROUP) && (
                <div className="space-y-0.5">
                  {/* Kein NavLink: die offene Seite steht nicht in „Zuletzt“, und die festen Einträge behalten ihre Kennung. */}
                  {recentItems.map((it) => (
                    <Link
                      key={it.to}
                      to={it.to}
                      onClick={() => setOpenMobile(false)}
                      data-recent="true"
                      data-testid={`admin-nav-recent-${it.to.split("/").pop() || "dashboard"}`}
                      className="flex items-center gap-3 px-3 py-2 rounded-sm tls-type-small font-semibold text-white/70 hover:text-white hover:bg-white/5 transition-all"
                    >
                      <it.icon className="w-4 h-4 shrink-0" />
                      <span className="tls-wrap">{it.label}</span>
                    </Link>
                  ))}
                </div>
              )}
            </div>
          )}
          {visibleGroups.map((group) => {
            const open = groupIsOpen(group.label);
            return (
              <div key={group.label} className="mb-3">
                <button
                  type="button"
                  onClick={() => toggleGroup(group.label)}
                  aria-expanded={open}
                  data-testid={`admin-nav-group-${group.label}`}
                  className="w-full flex items-center justify-between gap-2 px-3 py-1.5 tls-type-label text-quiet hover:text-white/80 transition-colors"
                >
                  <span className="tls-wrap">{group.label}</span>
                  <span className="flex items-center gap-1.5 shrink-0">
                    {!open && <span className="tabular-nums tracking-normal text-quiet">{group.items.length}</span>}
                    {group.label === activeGroup && !open && <span className="w-1.5 h-1.5 rounded-full bg-brand" />}
                    <ChevronDown className={`w-3 h-3 transition-transform ${open ? "" : "-rotate-90"}`} />
                  </span>
                </button>
                {open && (
                  <div className="space-y-0.5">
                    {group.items.map((it) => (
                      <NavLink
                        key={it.to}
                        to={it.to}
                        end={it.end}
                        onClick={() => setOpenMobile(false)}
                        data-testid={`admin-nav-${it.to.split("/").pop() || "dashboard"}`}
                        className={({ isActive }) =>
                          `flex items-center gap-3 px-3 py-2.5 scroll-my-3 rounded-sm tls-type-small font-semibold transition-all ${
                            isActive
                              ? "bg-brand/15 text-brand border-l-2 border-brand"
                              : "text-white/70 hover:text-white hover:bg-white/5"
                          }`
                        }
                      >
                        <it.icon className="w-4 h-4 shrink-0" />
                        <span className="min-w-0">
                          <span className="block tls-wrap">{it.label}</span>
                          {/* Untertitel nur in der Suche (#2111, N1): welche „Saison“ gemeint ist. */}
                          {searchQuery && it.hint ? <span className="block truncate tls-type-small font-normal text-quiet" data-testid={`admin-nav-hint-${it.to.split("/").pop()}`}>{it.hint}</span> : null}
                        </span>
                      </NavLink>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
          {visibleGroups.length === 0 && (searchQuery || !mfaHint) && (
            <div className="px-3 py-8 text-center tls-type-small text-quiet">
              <div>Keine Admin-Seite gefunden.</div>
              <button
                type="button"
                onClick={() => setNavQuery("")}
                className="mt-3 rounded-sm border border-brand/40 px-3 py-2 tls-type-label text-brand hover:bg-brand/10"
              >
                Suche leeren
              </button>
            </div>
          )}
        </nav>

        <div className="shrink-0 p-3 border-t border-white/10 space-y-2 bg-[#0A0A0A]">
          <Link
            to="/"
            data-testid="admin-exit-link"
            className="flex items-center gap-2 px-3 py-2 tls-type-label text-white/60 hover:text-brand"
          >
            <ExternalLink className="w-3.5 h-3.5" /> Public Seite
          </Link>
          <div className="px-3 pt-2 flex items-center justify-between">
            <div className="tls-type-small min-w-0">
              <div className="text-white font-semibold tls-wrap max-w-[130px]">{user?.display_name || user?.username}</div>
              <div className="tls-type-label text-brand">{roleLabel(user?.role)}</div>
            </div>
            <button
              onClick={async () => { if (await logout()) nav("/"); }}
              data-testid="admin-logout"
              className="inline-flex items-center gap-1.5 px-2 py-2 text-quiet border border-quiet/30 hover:bg-quiet/10 rounded-sm tls-type-label shrink-0"
              aria-label="Logout"
            >
              <LogOut className="w-4 h-4" />
              Logout
            </button>
          </div>
        </div>
        <style>{`.admin-scroll::-webkit-scrollbar{width:4px}.admin-scroll::-webkit-scrollbar-track{background:transparent}.admin-scroll::-webkit-scrollbar-thumb{background:rgba(255,255,255,0.08);border-radius:3px}.admin-scroll::-webkit-scrollbar-thumb:hover{background:rgba(35,170,225,0.4)}`}</style>
      </aside>

      {/* Mobile overlay: der Klick daneben ist nur eine Maus-Abkürzung - Escape und „Admin-Menü schließen“ sind der Weg für
          Tastatur und Vorleseprogramm, deshalb steht die Fläche nicht im Barrierefreiheitsbaum (#937). */}
      {openMobile && (
        <div
          data-testid="admin-menu-overlay"
          className="lg:hidden fixed inset-0 bg-black/60 z-30"
          aria-hidden="true"
          onClick={() => setOpenMobile(false)}
        />
      )}

      {/* Main */}
      <div className="flex-1 min-w-0">
        <div className="lg:hidden sticky top-0 z-30 bg-[#0A0A0A] border-b border-white/10 p-3 flex items-center justify-between">
          <button ref={menuButtonRef} onClick={() => setOpenMobile(true)} className="p-2" data-testid="admin-menu-open" aria-label="Admin-Menü öffnen" aria-expanded={openMobile}>
            <Menu className="w-5 h-5" />
          </button>
          <Logo size="sm" />
          <div className="w-9" />
        </div>
        <OfflineBar />
        <main id="main-content" tabIndex={-1} className="p-4 md:p-8 max-w-[1800px]">{children}</main>
      </div>
    </div>
  );
}
