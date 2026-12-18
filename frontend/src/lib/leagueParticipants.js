// Teilnehmerart einer Liga (#1629, P1 Solo-Grundlage; docs/LIGA.md „Solo-Liga“): Co-Teams oder Spieler (1 gegen 1). Die Art steht
// ab dem Anlegen fest, der Server prüft sie (services/league_participants.py). Ohne Feld ist eine Liga eine Team-Liga - wie vorher.
// Begriffe je Teilnehmerart (S12, #1629 P4): `leagueTerms` ist die eine Quelle für „Co-Team“, „Team“, „Captain“ und „Kader“ - in der
// Solo-Liga „Spieler“ und kein Captain, kein Kader. Der Server liefert nur die Art (`participant_kind` an der Liga, `team_mode` an der
// Staffel), die Wörter kommen von hier.

export const TEAM = "team";
export const SOLO = "solo";
export const PARTICIPANT_OPTIONS = [[TEAM, "Co-Teams"], [SOLO, "Spieler (1 gegen 1)"]];
const LABELS = Object.fromEntries(PARTICIPANT_OPTIONS);

// Dieselben Sätze wie im Server - die Verwaltung sagt vorab, was der Server sonst ablehnt.
export const KIND_FIXED_HINT = "Steht seit dem Anlegen fest. Für die andere Art eine neue Liga anlegen.";
export const SOLO_ONLY_ONE = "Solo-Liga: Jede Person spielt für sich – immer 1 gegen 1.";
// S8 (#1629, P3): Die Person checkt selbst ein - der Server nimmt dort nur 1 an.
export const SOLO_CHECKIN_ONE = "Solo-Liga: Die Person checkt selbst ein – immer 1.";
// Seit P2 (#1629) melden sich Spieler selbst an - die Staffel-Seite sagt, dass Zuteilen der zweite Weg ist.
export const SOLO_ASSIGN_HINT = "Spieler melden sich auf der Ligaseite selbst an, die Anträge stehen im Eingang der Season. Hier teilst du eine Person direkt zu – hat sie einen offenen Antrag, gilt er damit als angenommen.";
// Was in der Solo-Liga noch mit Co-Teams rechnet: Los und Nachmeldungen. Kaderübersicht je Person seit P3 (S8), Startrechte und
// Folge-Season seit P4 (S9).
export const SOLO_TEAM_PANELS_FOLLOW = "Solo-Liga: Das Auslosen auf mehrere Staffeln folgt in einem späteren Ausbau. Spieler teilst du im Eingang einer Staffel zu.";

// ---------------------------------------------------------------- Begriffe je Teilnehmerart (S12)

// `entry`: wer sich anmeldet und in der Staffel steht (Verwaltung, Anmeldung, Startrechte). `side`: wer öffentlich gegeneinander
// spielt (Ligaseite, Tabelle, Spielplan). `captain`/`roster`: gibt es nur bei Co-Teams - in der Solo-Liga `null`, die Stelle fällt weg.
// `the`/`acc`: mit Artikel im Wer- und Wen-Fall („das Team“, „der Spieler“/„den Spieler“), `it`: das Fürwort („es“, „er“), `dative`:
// die Mehrzahl im Wem-Fall („von 8 Spielern“) - Deutsch braucht das alles. `home`: die Heimseite im Wes-Fall.
// `you`: die Ansprache der eigenen Seite - das Co-Team als „ihr“, die Person der Solo-Liga als „du“ (Startrechte, Anmeldung, Regelwerk).
const TERMS = {
  [TEAM]: {
    kind: TEAM,
    entry: { one: "Co-Team", many: "Co-Teams", the: "das Co-Team", acc: "das Co-Team", it: "es", dative: "Co-Teams" },
    side: { one: "Team", many: "Teams", the: "das Team", acc: "das Team", it: "es", dative: "Teams" },
    home: "des Heimteams",
    captain: { one: "Captain", many: "Captains" },
    leads: "Captain und Vertreter",
    roster: "Kader",
    you: { play: "Ihr spielt", stay: "bleibt ihr", stayUpper: "Ihr bleibt", own: "Eure", ownLower: "eure", have: "habt",
      contact: "meldet euch dort", yours: "eurer Liga", next: "das nächste Team", consentMissing: "Dein Co-Team hat noch nicht zugestimmt.",
      rather: (back) => `Wer lieber in ${back} bleibt, lehnt bis zum Start ab.` },
  },
  [SOLO]: {
    kind: SOLO,
    entry: { one: "Spieler", many: "Spieler", the: "der Spieler", acc: "den Spieler", it: "er", dative: "Spielern" },
    side: { one: "Spieler", many: "Spieler", the: "der Spieler", acc: "den Spieler", it: "er", dative: "Spielern" },
    home: "der Heimseite",
    captain: null,
    leads: null,
    roster: null,
    you: { play: "Du spielst", stay: "bleibst du", stayUpper: "Du bleibst", own: "Deine", ownLower: "deine", have: "hast",
      contact: "melde dich dort", yours: "deiner Liga", next: "den nächsten Spieler", consentMissing: "Du hast noch nicht zugestimmt.",
      rather: (back) => `Bleibst du lieber in ${back}, lehnst du bis zum Start ab.` },
  },
};

/** Satzanfang: „das Team“ → „Das Team“. */
export function upperFirst(text) {
  const value = String(text || "");
  return value ? value[0].toUpperCase() + value.slice(1) : value;
}

/**
 * Die Art aus allem, was eine Seite gerade hat: die Art selbst („solo“), eine Liga (`participant_kind`), eine Staffel (`team_mode` mit
 * `league_context`), eine Antwort mit `kind` bzw. `participant_kind` oder ein Objekt mit `league`. Ohne Angabe: Team - wie vorher.
 */
export function kindOf(source) {
  if (source === SOLO || source === TEAM) return source;
  if (!source || typeof source !== "object") return TEAM;
  if (source.participant_kind) return source.participant_kind === SOLO ? SOLO : TEAM;
  if (source.kind === SOLO) return SOLO;
  if (source.league_context) return isSoloStaffel(source) ? SOLO : TEAM;
  if (source.league) return kindOf(source.league);
  return TEAM;
}

// Ganze Sätze, die nur die Ansprache wechseln (#2815, Spielbetrieb): `say(team, solo)` gibt den Satz der eigenen Art zurück - in der
// Solo-Liga per Du an die Person, sonst wie bisher an das Team („ihr“). So bleibt der Team-Satz unverändert daneben stehen.
TERMS[TEAM].say = (team) => team;
TERMS[SOLO].say = (team, solo) => solo;

/** Das Begriffsprofil: `{kind, entry, side, captain, leads, roster, you, say}` - Wörter je Ein- und Mehrzahl. */
export function leagueTerms(source) {
  return TERMS[kindOf(source)];
}

/** „1 Co-Team“, „3 Co-Teams“, „3 Spieler“ - Zahl und Wort in der passenden Zahl. `word`: `{one, many}` aus dem Profil. */
export function countOf(count, word) {
  const value = Number(count) || 0;
  return `${value} ${value === 1 ? word.one : word.many}`;
}

export function participantKind(league) {
  return league?.participant_kind === SOLO ? SOLO : TEAM;
}

export function isSoloLeague(league) {
  return participantKind(league) === SOLO;
}

/** Eine Staffel einer Solo-Liga: Liga-Rahmen und Teilnahme „solo“ (die Staffel übernimmt die Art beim Anlegen). */
export function isSoloStaffel(tournament) {
  return Boolean(tournament?.league_context) && tournament?.team_mode === SOLO;
}

export function participantLabel(league) {
  return LABELS[participantKind(league)];
}

/** Darf dieses Spiel eine Solo-Liga tragen? Ohne Angabe wie im Spiel-Modell: ja. */
export function gameAllowsSolo(game) {
  return game?.supports_solo !== false;
}

/** Das Wort für die Teilnehmer einer Staffel: „Spieler“ in der Solo-Liga, sonst „Co-Team“ (aus dem Profil, S12). */
export function entrantWords(tournament) {
  const { entry, kind } = leagueTerms(isSoloStaffel(tournament) ? SOLO : TEAM);
  return { ...entry, none: `Noch kein ${entry.one} in dieser Staffel.`, search: kind === SOLO ? "Spieler suchen" : "Co-Team oder Team suchen" };
}
