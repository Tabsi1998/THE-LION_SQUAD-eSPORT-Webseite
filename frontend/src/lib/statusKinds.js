// Zustands-Schilder (#1306, Fabians Variante C - gefüllt fürs Wichtige): zehn Arten mit fester Bedeutung, jede mit
// Symbol und Wort. Diese Tabelle ordnet jeden bekannten Zustand einer Art und einem Wort zu - nirgends steht mehr ein
// Rohwert wie „in_progress“ oder „CHECK-IN OFFEN“. Dieselben Werte stehen in docs/status-kinds.json (die App hält
// mobile/src/lib/statusKinds.ts gleich), das Aussehen je Art in styles/system.css (.tls-status-chip); lib/statusKinds.test.js hält alle drei gleich.
// Die Wörter folgen der Wortliste (#1238): normal geschrieben, kurz, Check-in bleibt englisch.

/** Die zehn Arten in fester Reihenfolge (so stehen sie auch in der Doku und im Bildvergleich). „Frei“ (Station) kam
 *  nach Fabians Entscheidung vom 27.11. als zehnte Art dazu: grüner Rahmen, keine Füllung. */
export const STATUS_KIND_ORDER = ["soon", "registration", "checkin", "free", "live", "joined", "waiting", "problem", "done", "cancelled"];

/** Name und Symbol je Art. Gefüllt sind nur „Anmeldung offen“ und „Check-in offen“, rot ist nur „Läuft“. */
export const STATUS_KINDS = {
  soon: { label: "Bald", icon: "clock" },
  registration: { label: "Anmeldung offen", icon: "user-plus", filled: true },
  checkin: { label: "Check-in offen", icon: "circle-check", filled: true },
  free: { label: "Frei", icon: "plug" },
  live: { label: "Läuft", icon: "live-dot", pulse: true },
  joined: { label: "Du bist dabei", icon: "check" },
  waiting: { label: "Wartet", icon: "hourglass" },
  problem: { label: "Problem", icon: "triangle-alert" },
  done: { label: "Beendet", icon: "flag" },
  cancelled: { label: "Abgesagt", icon: "ban" },
};

/** Ruhige Spielart einer Art (Fabians Entscheidung Nr. 303 vom 28.11.): Cyan heißt „du“ - eine fremde bestätigte
 *  Anmeldung zeigt dieselbe Art mit Haken, aber in ruhigem Grau. Die Spielart steht als dritter Wert am Zustand. */
export const STATUS_VARIANTS = {
  quiet: ["joined"],
};

/** Jeder bekannte Zustand: [Art, Wort] oder [Art, Wort, Spielart]. Phasen (public_phase), Status von Turnier, Event, Fast Lap und Saison, Spiele,
 *  Anmeldungen und Stationen - ein Schlüssel heißt überall dasselbe. */
export const STATUS_STATES = {
  // Turnier, Event, Fast Lap, Saison (Status und öffentliche Phase)
  draft: ["waiting", "Entwurf"],
  scheduled: ["soon", "Angekündigt"],
  announced: ["soon", "Angekündigt"],
  upcoming: ["soon", "Bald"],
  registration_pending: ["soon", "Anmeldung öffnet"],
  registration_open: ["registration", "Anmeldung offen"],
  registration_closed: ["soon", "Anmeldung geschlossen"],
  check_in: ["checkin", "Check-in offen"],
  checkin_open: ["checkin", "Check-in offen"],
  live: ["live", "Läuft"],
  in_progress: ["live", "Läuft"],
  running: ["live", "Läuft"],
  active: ["live", "Läuft"],
  day_break: ["waiting", "Pause"],
  paused: ["waiting", "Pausiert"],
  completed: ["done", "Beendet"],
  results_published: ["done", "Ergebnisse da"],
  archived: ["done", "Archiviert"],
  cancelled: ["cancelled", "Abgesagt"],
  // Spiele
  preview: ["waiting", "Vorschau"],
  pending: ["waiting", "Ausstehend"],
  ready: ["soon", "Bereit"],
  waiting_result: ["waiting", "Wartet auf Ergebnis"],
  disputed: ["problem", "Klärung"],
  forfeit: ["done", "Wertung"],
  bye: ["done", "Freilos"],
  // Anmeldungen (Teilnehmerlisten, Verwaltung): fremde Anmeldungen ruhig grau - Cyan bekommt nur die eigene (own).
  approved: ["joined", "Bestätigt", "quiet"],
  registered: ["joined", "Angemeldet", "quiet"],
  checked_in: ["joined", "Eingecheckt", "quiet"],
  waitlist: ["waiting", "Warteliste"],
  waitlisted: ["waiting", "Warteliste"],
  rejected: ["cancelled", "Abgelehnt"],
  declined: ["cancelled", "Abgelehnt"],
  no_show: ["cancelled", "Nicht erschienen"],
  withdrawn: ["cancelled", "Ausgetreten"],
  disqualified: ["cancelled", "Disqualifiziert"],
  // Stationen
  free: ["free", "Frei"],
  busy: ["live", "Belegt"],
  in_use: ["live", "Belegt"],
  broken: ["problem", "Defekt"],
  reserved: ["waiting", "Reserviert"],
  // Turnier und Fast Lap mit mehr als einer Plattform (#2679): eine Eigenschaft, kein Ablauf - ruhig grau mit Haken wie
  // eine fremde Anmeldung, nie Cyan (das heißt „du“).
  crossplay: ["joined", "Crossplay", "quiet"],
  // Liga-Verwaltung (#2610): eigene Etiketten auf Schilder umgestellt. Die Schlüssel tragen ihren Bereich als Vorsilbe, weil dieselben
  // Rohwerte dort anderes heißen („accepted“ ist beim Startrecht „Zugesagt“). Verwaltungszeilen sind nie „du“: „joined“ immer ruhig.
  // Startrechte (#1627, F.2a)
  start_right_forecast: ["soon", "Prognose"],
  start_right_confirmed: ["joined", "Automatisch dabei", "quiet"],
  start_right_offered: ["waiting", "Zusage offen"],
  start_right_accepted: ["joined", "Zugesagt", "quiet"],
  start_right_participating: ["joined", "Spielt mit", "quiet"],
  start_right_declined: ["cancelled", "Abgemeldet"],
  start_right_expired: ["cancelled", "Verfallen"],
  start_right_revoked: ["cancelled", "Zurückgenommen"],
  start_right_rejected: ["cancelled", "Abgelehnt"],
  start_right_waitlist: ["waiting", "Warteliste"],
  // Spiel-ID im Kader einer Season (#2108)
  id_locked: ["joined", "Festgehalten", "quiet"],
  id_pending: ["waiting", "Im Profil"],
  id_missing: ["problem", "Fehlt"],
  // Eine neue ID nach dem Stichtag ist eine offene Aufgabe der Leitung: orange (Review #2610).
  id_late: ["problem", "Wartet auf Freigabe"],
  id_format: ["problem", "Format passt nicht"],
  id_taken: ["problem", "ID schon vergeben"],
  id_banned: ["problem", "Gesperrt"],
  id_sanctioned: ["problem", "Spielsperre"],
  id_free: ["joined", "Keine Pflicht-ID", "quiet"],
  // Plätze über Staffeln hinweg (#1627): entschieden ist ruhig, ein Gleichstand ist ein Problem
  zone_up: ["done", "Steigt auf"],
  zone_down: ["done", "Steigt ab"],
  zone_tie: ["problem", "Gleichstand"],
  zone_stays: ["done", "Bleibt"],
  // Vorfälle im Spiel (D.5) und der Stand einer Map
  incident_proposed: ["waiting", "Wartet auf Antwort"],
  incident_agreed: ["joined", "Einig", "quiet"],
  incident_in_review: ["problem", "In Klärung"],
  incident_decided: ["done", "Entschieden"],
  incident_withdrawn: ["cancelled", "Zurückgezogen"],
  incident_closed: ["done", "Geschlossen"],
  map_clarification: ["problem", "In Klärung"],
  map_surplus: ["done", "Zählt nicht"],
  // Fassungen eines Endstands und Entscheide der Leitung
  version_active: ["joined", "Gilt", "quiet"],
  version_replaced: ["done", "Ersetzt"],
  decision_void: ["done", "Gilt nicht mehr"],
  // Abschluss einer Staffel und Playoffs/Relegation im Reiter „Abschluss“: was offen ist, ist orange; das Wort „3 offen“ setzt die Stelle
  close_closed: ["done", "Abgeschlossen"],
  close_ready: ["soon", "Bereit zum Abschluss"],
  close_blocked: ["problem", "Offen"],
  postseason_waiting: ["waiting", "Wartet"],
  postseason_ready: ["soon", "Bereit zum Anlegen"],
  postseason_created: ["soon", "Angelegt"],
  postseason_closed: ["done", "Abgeschlossen"],
  postseason_none: ["done", "Keine Playoffs"],
  // Strafen im Wettbewerb (E.3): eine geltende Strafe ist orange - rot ist nur „Läuft“
  sanction_provisional: ["waiting", "Vorläufig"],
  sanction_active: ["problem", "Gilt"],
  sanction_served: ["done", "Abgelaufen"],
  sanction_revoked: ["cancelled", "Widerrufen"],
  // Verfahren (E.2) im Eingang des Reiters „Proteste“: ein offenes Verfahren wartet auf die Leitung - orange, nicht rot
  procedure_open: ["problem", "Offen"],
  procedure_withdrawn: ["cancelled", "Zurückgezogen"],
  procedure_decided: ["done", "Entschieden"],
  // Meldungen der Community in der Moderation (#1403): eine offene Meldung braucht eine Entscheidung - orange, nicht rot
  report_open: ["problem", "Offen"],
  report_reviewing: ["waiting", "In Prüfung"],
  report_justified: ["done", "Berechtigt"],
  report_resolved: ["done", "Erledigt"],
  report_dismissed: ["cancelled", "Verworfen"],
  // Finanzen (#1377): Rechnungsaufträge (`billing_…`) und Zahlungsstand aus Dolibarr (`payment_…`). Was die Finanzverwaltung
  // klären muss, ist orange; das Wort kommt vom Server (`labels`, `payment_label`), die Tabelle ist der Rückfall.
  billing_pending: ["waiting", "Neu"],
  billing_waiting_write_access: ["waiting", "Schreibzugriff fehlt"],
  billing_waiting_link: ["waiting", "Geschäftspartner fehlt"],
  billing_waiting_review: ["problem", "Zuordnung prüfen"],
  billing_ready: ["soon", "Bereit"],
  billing_held: ["waiting", "Wartet auf Freigabe"],
  billing_invoiced: ["done", "Rechnung angelegt"],
  billing_cancelled: ["cancelled", "Storniert"],
  billing_failed: ["problem", "Gescheitert"],
  payment_draft: ["waiting", "Entwurf"],
  payment_validated: ["waiting", "Freigegeben"],
  payment_open: ["waiting", "Offen"],
  payment_partial: ["waiting", "Teilweise bezahlt"],
  payment_paid: ["done", "Bezahlt"],
  payment_paid_reduced: ["done", "Bezahlt mit Abzug"],
  payment_overdue: ["problem", "Überfällig"],
  payment_overpaid: ["problem", "Überzahlung"],
  payment_credited: ["done", "Gutgeschrieben"],
  payment_abandoned: ["cancelled", "Aufgegeben"],
  // Speziallinks und Zugangslinks (#1377): ein gültiger Link ist eine Eigenschaft - ruhig grau mit Haken, nie Cyan
  access_active: ["joined", "Aktiv", "quiet"],
  access_revoked: ["cancelled", "Deaktiviert"],
  access_expired: ["done", "Abgelaufen"],
  access_exhausted: ["done", "Limit erreicht"],
};

/** Die eigene Anmeldung („Dein Stand“, Dashboard): dieselben Arten, Wörter in der Du-Form. */
export const OWN_STATUS_STATES = {
  approved: ["joined", "Du bist dabei"],
  registered: ["joined", "Du bist dabei"],
  checked_in: ["joined", "Eingecheckt"],
  pending: ["waiting", "Wartet auf Freigabe"],
  cancelled: ["cancelled", "Abgemeldet"],
};

/** Der eigene Stand als Plakette („Mein Kalender“, Eventliste, Event-Programm): das Wort kommt vom Server, die Art von
 *  hier - Warteliste und Anfrage warten, Gefahrenes und Erledigtes ist vorbei, alles andere heißt „du bist dabei“
 *  (angemeldet, eingecheckt, zugesagt, Schicht). */
export const OWN_BADGE_KINDS = {
  waitlist: "waiting",
  waitlisted: "waiting",
  pending: "waiting",
  requested: "waiting",
  driven: "done",
  done: "done",
};

/** Die Art zum eigenen Stand (siehe OWN_BADGE_KINDS), sonst „joined“. */
export function ownBadgeKind(state) {
  return OWN_BADGE_KINDS[String(state ?? "").trim().toLowerCase()] || "joined";
}

/** Zustände, die „Läuft“ zeigen, deren Punkt aber still steht (Fabians Entscheidung vom 27.11.): eine Saison läuft
 *  Monate, ein Puls hieße „gerade jetzt“. */
export const STILL_STATES = ["active"];

/** Ein unbekannter Zustand zeigt nie den Rohwert: ruhig, mit dem Wort der Stelle oder „Unbekannt“. */
export const UNKNOWN_STATUS = { kind: "waiting", word: "Unbekannt", known: false, pulse: false, variant: null };

const normalize = (status) => String(status ?? "").trim().toLowerCase();

/** Art und Wort zu einem Zustand: `{ kind, word, known, pulse, variant }`. `own` nimmt die Du-Form der eigenen
 *  Anmeldung (immer ohne ruhige Spielart). `pulse` sagt, ob der Punkt bei „Läuft“ pulsiert - still bei den
 *  STILL_STATES. `variant` ist die Spielart („quiet“) oder null. */
export function statusKind(status, { own = false } = {}) {
  const key = normalize(status);
  const hit = (own && OWN_STATUS_STATES[key]) || STATUS_STATES[key];
  if (!hit) return { ...UNKNOWN_STATUS };
  return {
    kind: hit[0], word: hit[1], known: true, variant: hit[2] || null,
    pulse: Boolean(STATUS_KINDS[hit[0]].pulse) && !STILL_STATES.includes(key),
  };
}

/** Nur das Wort - für Stellen, die kein Schild zeigen (Vorlesetext, TV-Kopf). */
export function statusWord(status, options) {
  return statusKind(status, options).word;
}

/** Ist der Zustand bekannt? */
export function isKnownStatus(status) {
  return Object.hasOwn(STATUS_STATES, normalize(status));
}
