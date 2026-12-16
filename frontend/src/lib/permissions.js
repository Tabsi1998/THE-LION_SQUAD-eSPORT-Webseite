// Rechte nach Bereichen (#287): Spiegel von backend/services/permissions.py.
// Der Server schickt die Bereiche mit (`user.areas`); fehlt das Feld (älterer
// Server, Tests), leiten wir sie aus der Rolle ab.

export const AREAS = ["tournaments", "leagues", "content", "club", "finance", "system", "moderation"];
export const ADMIN_AREAS = ["tournaments", "leagues", "content", "club", "finance", "system"];
export const GRANTABLE_AREAS = ["tournaments", "leagues", "content", "club", "finance"];

export const AREA_LABELS = {
  tournaments: "Turnierleitung",
  leagues: "Ligen",
  content: "Redaktion",
  club: "Vereinsverwaltung",
  finance: "Finanzen",
  system: "System",
  moderation: "Moderation",
};

export const AREA_HINTS = {
  tournaments: "Turniere, Events, Stationen, Fast Lap, Saisons, Gewinne – keine Liga",
  leagues: "Alle Ligen: Seasons, Staffeln, Kader, Spiele, Ergebnisse, Zuständige",
  content: "News, Galerie, Medien, Sponsoren, Partner, Referenzen, CMS, Sticker, Achievements",
  club: "Mitglieder, Anträge, Dokumente, Vorteile, Vorstand, Kontakt-Inbox, Benutzer",
  finance: "Kosten an Events und Turnieren, Rechnungsaufträge, Freigaben",
  system: "Einstellungen, Game-Server, Betrieb, Logs, Audit, App-Versionen",
  moderation: "Meldungen und Chats",
};

export const ROLE_AREAS = {
  superadmin: AREAS,
  club_admin: AREAS,
  tournament_admin: ["tournaments", "moderation"],
  moderator: ["moderation"],
  player: [],
};

// Zuständigkeiten je Liga (#2203): Spiegel von `CAPABILITIES` in backend/services/league_permissions.py.
export const LEAGUE_CAPABILITIES = [
  { key: "manage", label: "Liga verwalten", hint: "Liga bearbeiten, Seasons anlegen, Staffel starten, pausieren und sperren" },
  { key: "season", label: "Season konfigurieren", hint: "Vorgaben, Map-Pool, Liga N, Staffeln, Spielplan" },
  { key: "applications", label: "Teams freigeben", hint: "Co-Teams zuteilen und herausnehmen" },
  { key: "roster", label: "Kader prüfen", hint: "Spiel-IDs einsehen und neue IDs freigeben" },
  { key: "matches", label: "Spiele betreuen", hint: "Termine festlegen, Terminvorschläge entscheiden" },
  { key: "results", label: "Ergebnisse korrigieren", hint: "Ergebnisse eintragen und korrigieren, kampflos werten" },
  { key: "disputes", label: "Proteste", hint: "Streitfälle entscheiden" },
  { key: "sanctions", label: "Strafen", hint: "Strafen verhängen – kommt später" },
  { key: "rules", label: "Regeln veröffentlichen", hint: "Regeltext der Season" },
];

export const ROLE_LABELS = {
  player: "Spieler",
  moderator: "Moderator",
  tournament_admin: "Turnierleitung",
  club_admin: "Club-Admin",
  superadmin: "Superadmin",
};

/** Die Bereiche einer Person – vom Server, sonst aus der Rolle. */
export function areasOf(user) {
  if (!user) return [];
  if (Array.isArray(user.areas)) return user.areas.filter((area) => AREAS.includes(area));
  const fromRole = ROLE_AREAS[user.role] || [];
  const granted = Array.isArray(user.granted_areas) ? user.granted_areas : [];
  return AREAS.filter((area) => fromRole.includes(area) || granted.includes(area));
}

export function hasArea(user, ...areas) {
  const held = areasOf(user);
  return areas.flat().some((area) => held.includes(area));
}

export function isAnyAdmin(user) {
  return hasArea(user, ...ADMIN_AREAS);
}

// Zwei-Faktor (#291, #1028): jeder Bereich außer Moderation gilt erst mit bestätigter Zwei-Faktor-Anmeldung -
// wie `MFA_AREAS` und `needs_mfa` im Server. Helfer-Einsätze je Turnier brauchen sie nicht.
export const MFA_AREAS = new Set(ADMIN_AREAS);

/** Ist die Zwei-Faktor-Anmeldung im Adminbereich Pflicht (#2954)? Der Server schickt den Schalter mit
 * (`admin_mfa_enforced`); ab Werk ist sie nur empfohlen. Fehlt das Feld (älterer Server), gilt die Pflicht. */
export function adminSecondFactorEnforced(user) {
  return user?.admin_mfa_enforced !== false;
}

export function needsSecondFactor(user) {
  if (user && !adminSecondFactorEnforced(user)) return false;
  return !(user?.mfa_enabled && user?.auth_mfa_verified);
}

/** Adminbereich ohne eingerichtete Zwei-Faktor-Anmeldung, solange sie nur empfohlen ist (#2954): ein Hinweis, der nichts sperrt. */
export function adminSecondFactorRecommended(user) {
  return isAnyAdmin(user) && !adminSecondFactorEnforced(user) && !user?.mfa_enabled;
}

/** Darf die Person einen der Bereiche jetzt benutzen? Derselbe Vertrag wie `area_refusal`/`require_area` im Server
 * (#1479): einer der Bereiche vorhanden, und sobald die Liste einen Bereich mit Zwei-Faktor enthält, ist sie bestätigt -
 * auch wenn die Person aus der Liste nur Moderation hat. */
export function canUseArea(user, ...areas) {
  const wanted = areas.flat();
  if (!user || !hasArea(user, ...wanted)) return false;
  return !(wanted.some((area) => MFA_AREAS.has(area)) && needsSecondFactor(user));
}

/** Turnierleitung über alle Turniere (Rolle oder Freigabe), aber noch ohne bestätigte Zwei-Faktor-Anmeldung. */
export function leadWithoutSecondFactor(user) {
  return hasArea(user, "tournaments") && needsSecondFactor(user);
}

/** Irgendein Adminbereich, aber noch ohne bestätigte Zwei-Faktor-Anmeldung: statt der Verwaltung „2FA einrichten“. */
export function adminWithoutSecondFactor(user) {
  return isAnyAdmin(user) && needsSecondFactor(user);
}

/** Ein Helfer-Einsatz in einem Turnier oder einer Fast Lap (#1352) - gilt ohne Zwei-Faktor, wie im Server. */
export function hasHelperAssignment(user) {
  return Boolean(user?.has_staff_assignment);
}

/** Captain einer externen Serie (#1749) - der Server setzt `has_series_captain`, solange ein Recht heute gilt. Öffnet
 * „Mein Dienst“ mit „Meine Serien“ und die Seite der Saison; die Seiten selbst verlangen Zwei-Faktor, die Routen prüfen
 * jede Serie einzeln. */
export function hasSeriesCaptain(user) {
  return Boolean(user?.has_series_captain);
}

/** Zuständig in einer Liga (#2203) - der Server setzt `has_league_staff`. Öffnet „Mein Dienst“ und die Liga-Seiten; die Seiten
 * verlangen Zwei-Faktor, die Routen prüfen jede Liga und jede Zuständigkeit einzeln. */
export function hasLeagueStaff(user) {
  return Boolean(user?.has_league_staff);
}

/** Eingeteilt in einem veröffentlichten Dienstplan (#2635) - der Server setzt `has_duty_roster`. Öffnet „Mein Dienst“ auch für
 * Community-Konten ohne Bereich; die Seite des Dienstes prüft der Server selbst. */
export function hasDutyRoster(user) {
  return Boolean(user?.has_duty_roster);
}

/** Wohin /admin führt (#1352, #1353):
 * - „dashboard“: ein Verwaltungsbereich mit bestätigter Zwei-Faktor-Anmeldung (auch Finanzen, #992) - wie
 *   `require_dashboard` im Server;
 * - „duty“: „Mein Dienst“ für Helfer mit Einsatz, Captains externer Serien (#1749), Zuständige einer Liga (#2203) und Eingeteilte eines
 *   Dienstplans (#2635) - auch ein Admin, der die Zwei-Faktor-Anmeldung noch nicht hat;
 * - „mfa“: Verwaltungsbereich ohne Zwei-Faktor und ohne Einsatz - erst einrichten;
 * - „moderation“: nur Moderation - direkt zu den Meldungen;
 * - „none“: kein Dienst - „Kein Zugriff“ mit dem freundlichen Satz statt der Bereichsliste;
 * - „login“: nicht angemeldet. */
export function adminHome(user) {
  if (!user) return "login";
  if (canUseArea(user, ...ADMIN_AREAS)) return "dashboard";
  if (hasHelperAssignment(user) || hasSeriesCaptain(user) || hasLeagueStaff(user) || hasDutyRoster(user)) return "duty";
  if (isAnyAdmin(user)) return "mfa";
  if (canUseArea(user, "moderation")) return "moderation";
  return "none";
}

/** „Mein Dienst“ statt „Admin“ im Benutzermenü (#1352): kein nutzbarer Verwaltungsbereich, aber Moderation oder ein
 * Helfer-Einsatz. Beide Einträge führen nach /admin. */
export function showsDutyEntry(user) {
  return ["duty", "moderation"].includes(adminHome(user));
}

/** Zwei-Faktor wohnt unter Mein Bereich → Konto & Sicherheit (#258, #2059); `mfa=required` erklärt dort, warum (#348). */
export function mfaSetupPath(next = "", reason = "required") {
  // `recommended` (#2954): Hinweis statt Pflicht, solange der Superadmin die Pflicht nicht eingeschaltet hat.
  const params = new URLSearchParams({ mfa: reason === "recommended" ? "recommended" : "required" });
  if (next) params.set("next", next);
  return `/einstellungen/konto?${params.toString()}`;
}

export function roleLabel(role) {
  return ROLE_LABELS[role] || role || "";
}

export function areaLabel(area) {
  return AREA_LABELS[area] || area;
}

/** „Turnierleitung“ oder „Redaktion“ – für Hinweise, wenn ein Bereich fehlt. */
export function areaList(areas) {
  return areas.flat().map((area) => `„${areaLabel(area)}“`).join(" oder ");
}
