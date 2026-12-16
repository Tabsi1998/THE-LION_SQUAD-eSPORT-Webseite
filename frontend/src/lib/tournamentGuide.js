// Turnier-Leitfaden (#228, Block 16): welches Turnier man wie einstellt. Der Text wird mit der
// Software ausgeliefert, damit er zu den Feldern passt. Drei Teile: der Ablauf unabhängig vom
// Spiel, die Turnierformen mit Teamgröße und Serie, und welches Format wofür. Jede Empfehlung
// zeigt auf das Feld im Formular „Turnier anlegen“ (`field`) – Schritt 2 (Voreinstellung
// übernehmen, #368) hängt daran.

export const GUIDE_STEPS = [
  {
    key: "rules-first",
    title: "Regelwerk, Format und Seeding vor der Anmeldung veröffentlichen",
    why: "Wer sich anmeldet, weiß, worauf er sich einlässt. Nachträgliche Änderungen kosten Vertrauen und Zeit im Streitfall.",
    how: "Regeln in das Feld „Regeln“, Format und Sichtbarkeit setzen, erst dann „Anmeldung öffnet“.",
    fields: ["Regeln", "Format", "Sichtbarkeit", "Anmeldung öffnet"],
  },
  {
    key: "check-in",
    title: "Check-in 30 bis 60 Minuten vor dem Start",
    why: "So sieht die Turnierleitung vor dem ersten Match, wer wirklich da ist. Mit dem Ende des Check-ins entsteht der Baum aus den Eingecheckten; bis dahin rücken Wartende nach. Wer danach kommt, rückt auf einen freien Platz nach (auch neben einem Freilos), solange dessen erstes Spiel nicht begonnen hat.",
    how: "„Check-in öffnet“ eine Stunde vor Start, „Check-in endet“ zehn Minuten vor Start.",
    fields: ["Check-in öffnet", "Check-in endet"],
  },
  {
    key: "forfeit",
    title: "Nicht erschienen: nach 10 bis 15 Minuten Forfeit",
    why: "Ein Turnier, das auf einen Spieler wartet, verliert alle anderen. Eine feste Frist ist fair, weil sie vorher bekannt ist.",
    how: "Frist in die Regeln schreiben (Standard: vor Ort 10 Minuten ab Aufruf, online 15 Minuten; einstellbar unter „Fristen“). Nach Ablauf schlägt die Seite „kampflos verloren“ vor – die Turnierleitung bestätigt oder verlängert.",
    fields: ["Regeln", "Fristen", "Nicht erschienen im Ergebnis-Fenster"],
  },
  {
    key: "groups",
    title: "Ab etwa 32 Teilnehmern: Gruppenphase statt reinem K.-o.",
    why: "Ein reiner K.-o.-Baum mit 32 Teilnehmern ist für die Hälfte nach einem Spiel vorbei. Gruppen geben jedem mehrere Partien.",
    how: "Format „Gruppenphase“; „Gruppen generieren“ fragt nach der Zahl der Gruppen – Teilnehmer geteilt durch 4 bis 8. Das Heimrecht ist je Gruppe fair verteilt; bei Punktgleichheit entscheidet, was unter „Bei Punktgleichheit in der Tabelle“ gewählt ist (Vorgabe: direkter Vergleich). Danach legt ihr im Reiter „Gruppen“ die K.-o.-Phase an: Die Besten ziehen über Kreuz ein oder werden nach der Gruppenphase ausgelost, das Best of stellt ihr je Phase und Runde ein (etwa Gruppe Bo1, Finale Bo5).",
    fields: ["Format", "Gruppen generieren", "Bei Punktgleichheit in der Tabelle"],
  },
  {
    key: "disputes",
    title: "Streitfall-Ablauf und Verhaltensregeln festlegen",
    why: "Ein gemeldetes Ergebnis, das der Gegner bestreitet, braucht einen vorher bekannten Weg – sonst entscheidet, wer lauter ist.",
    how: "In die Regeln: Beweise (Screenshot, Aufzeichnung), wer entscheidet, wie schnell. Konflikte landen in der Tageszentrale.",
    fields: ["Regeln", "Ergebnis-Konflikte"],
  },
  {
    key: "matchdays",
    title: "Über Wochen: Termine in Spielwochen statt starrer Uhrzeit",
    why: "Ein Turnier über Wochen lebt davon, dass Teams ihre Partie in der Woche selbst ausmachen. Eine feste Uhrzeit für alle scheitert am Alltag. Für die Vereinsliga mit Seasons und Staffeln gibt es Admin → Liga.",
    how: "Format „Jeder gegen jeden – Hin- und Rückrunde“ (oder „– einfach“), Austragung online. Unter „Spielwochen“ Dauer, Standardtag und Standarduhrzeit setzen; „Terminplanung: Teilnehmer schlagen vor“. Der geltende Termin steht dann in der Partie.",
    fields: ["Format", "Spielwochen", "Standarduhrzeit", "Terminplanung"],
  },
];

export const GUIDE_FORMATS = [
  { key: "single_elim", label: "Einzelausscheidung", when: "Ein Abend, ein Sieger. Wer verliert, ist draußen – schnell, aber für die Hälfte nach einem Spiel vorbei." },
  { key: "double_elim", label: "Doppel-K.-o.", when: "Eine Niederlage soll nicht sofort das Aus sein. Gut für kleine Felder mit Zeit für ein Loser Bracket." },
  { key: "swiss", label: "Schweizer System", when: "Viele Teilnehmer, kein fester Baum: Jeder spielt gleich viele Runden gegen ähnlich Starke, niemand zweimal gegen denselben. Schluss ist nach einer festen Rundenzahl oder nach Siegen und Niederlagen (3 Siege weiter, 3 Niederlagen raus); die nächste Runde kann von selbst starten. Übliche Gruppenphase bei Counter-Strike und Valorant." },
  { key: "groups", label: "Gruppenphase", when: "Ab etwa 32 Teilnehmern: Gruppen zu 4 bis 8, jeder spielt mehrere Partien; danach ziehen die Besten in eine K.-o.-Phase im selben Turnier ein." },
  { key: "round_robin", label: "Jeder gegen jeden – einfach", when: "Kleines Feld, alle sollen einmal gegeneinander spielen. Die Tabelle entscheidet – bei Punktgleichheit auf Wunsch der direkte Vergleich." },
  { key: "league", label: "Jeder gegen jeden über Wochen", when: "Hin- und Rückrunde über Wochen; jede Woche ein Spieltag, Termine machen die Teams aus. Die Vereinsliga mit Seasons und Staffeln läuft über Admin → Liga." },
  { key: "ffa", label: "Mehrspieler frei", when: "Alle gleichzeitig in einer Lobby – Rennen, Battle Royale, Party-Spiele. Ein Spiel mit allen, gewertet nach Platzierung. Mehrere Runden mit Gesamtwertung gibt es noch nicht – für mehrere Läufe gibt es den „Mehrspieler freien Turnierbaum“." },
];

// Voreinstellung (#368): dieselben Werte wie der RulePresetPicker im Formular – online melden
// Spieler, vor Ort wertet und plant die Turnierleitung.
const ONLINE = { event_mode: "online", result_entry_mode: "player_confirmed", schedule_mode: "player_proposal" };
const LOCAL = { event_mode: "local", result_entry_mode: "staff_only", schedule_mode: "fixed_by_staff" };
const solo = (extra) => ({ team_mode: "solo", team_size: 1, ...ONLINE, ...extra });
const team = (size, extra) => ({ team_mode: "team", team_size: size, ...ONLINE, ...extra });

// Felder, die eine Voreinstellung im Formular „Turnier anlegen“ setzen darf – sonst nichts.
export const PRESET_FIELDS = ["format", "team_mode", "team_size", "best_of", "event_mode", "result_entry_mode", "schedule_mode"];

// Turnierformen nach Spielart – Teamgröße, übliche Serie, Besonderheiten. Die Liste wächst mit
// den Spielen, die der Verein wirklich spielt. `preset` sind die Feldwerte für „Diese
// Voreinstellung übernehmen“ (#368): Format, Teamgröße, Best-of und die Spielregel-Vorgabe.
export const GUIDE_GAME_TYPES = [
  { key: "team-shooter", label: "Team-Shooter 5v5", examples: "Counter-Strike 2, Valorant, Rainbow Six Siege", team: "5v5", series: "Best of 1 in Gruppen, Best of 3 in Playoffs, Finale Best of 5", format: "swiss", notes: "Map-Veto vor der Partie; die Heimseite hostet. Schweizer System für die Gruppenphase, die Playoffs als eigenes Turnier im Doppel-K.-o.", preset: { format: "swiss", best_of: 1, ...team(5) } },
  { key: "cod", label: "Call of Duty", examples: "Call of Duty (Ligaregeln)", team: "4v4", series: "Best of 5", format: "double_elim", notes: "Feste Modusfolge, etwa Hardpoint, Search & Destroy, Control.", preset: { format: "double_elim", best_of: 5, ...team(4) } },
  { key: "moba", label: "MOBA", examples: "League of Legends, Dota 2", team: "5v5", series: "Best of 1 in Gruppen, Best of 3 bis 5 in Playoffs", format: "groups", notes: "Draft-Reihenfolge und Seitenwahl in die Regeln.", preset: { format: "groups", best_of: 1, ...team(5) } },
  { key: "arcade-sport", label: "Arcade-Sport 3v3", examples: "Rocket League", team: "3v3", series: "Gruppen und Playoffs Best of 5, Finale Best of 7", format: "groups", notes: "Kurze Spiele – viele Runden an einem Abend möglich.", preset: { format: "groups", best_of: 5, ...team(3) } },
  { key: "battle-royale", label: "Battle Royale", examples: "Fortnite, Warzone, Apex", team: "Solo, Duo oder Trio", series: "Ein Spiel mit allen, gewertet nach Platzierung", format: "ffa", notes: "Mehrere Runden mit Punkten über alle gibt es noch nicht – bis dahin eine Runde je Turnier; die Punktetabelle gehört in die Regeln.", preset: { format: "ffa", best_of: 1, ...solo() } },
  { key: "sport-1v1", label: "1v1 Sport", examples: "EA SPORTS FC, NBA 2K", team: "1v1", series: "Hin- und Rückspiel oder Best of 3", format: "league", notes: "Passt gut auf „Jeder gegen jeden über Wochen“.", preset: { format: "league", best_of: 3, ...solo() } },
  { key: "strategy-1v1", label: "1v1 Strategie", examples: "Age of Empires, StarCraft", team: "1v1", series: "Best of 3, Finale Best of 5", format: "double_elim", notes: "Fester Map-Pool ohne Wiederholung; ELO-Grenze für Amateurturniere.", preset: { format: "double_elim", best_of: 3, ...solo() } },
  { key: "fighting", label: "Fighting", examples: "Street Fighter, Tekken, Smash", team: "1v1", series: "Best of 3, ab Halbfinale Best of 5", format: "double_elim", notes: "Doppel-K.-o. ist hier Standard; Charakterwahl nach Sieg fest, Verlierer darf wechseln.", preset: { format: "double_elim", best_of: 3, ...solo() } },
  { key: "racing", label: "Rennen auf Zeit", examples: "F1, Gran Turismo, Mario Kart", team: "Solo", series: "Zeitfahren oder Rennen mit Punkten", format: "ffa", notes: "Für Zeitfahren die Fast-Lap-Challenge nutzen; ein Rennen als „Mehrspieler frei“ mit Platzierung, mehrere Läufe im „Mehrspieler freien Turnierbaum“.", preset: { format: "ffa", best_of: 1, ...solo() } },
  { key: "mobile", label: "Mobil", examples: "Brawl Stars, Clash Royale", team: "1v1 bis 3v3", series: "Best of 3", format: "single_elim", notes: "Kurze Partien; Check-in besonders wichtig, weil Handys wechseln.", preset: { format: "single_elim", best_of: 3, ...solo() } },
  { key: "party-lan", label: "Party und LAN", examples: "Mario Kart, Jackbox, Poker-Abend", team: "Solo oder Team", series: "Eine Runde je Turnier, gewertet nach Platzierung", format: "ffa", notes: "Vor Ort: Stationen und Check-in am Eingang; Ergebnisse trägt die Turnierleitung ein.", preset: { format: "ffa", best_of: 1, ...solo(LOCAL) } },
];

export function formatLabel(key) {
  return GUIDE_FORMATS.find((item) => item.key === key)?.label || key;
}

/** Die Voreinstellung einer Turnierform – oder null, wenn es sie nicht gibt. */
export function presetFor(key) {
  const kind = GUIDE_GAME_TYPES.find((item) => item.key === key);
  if (!kind?.preset) return null;
  return { label: kind.label, values: Object.fromEntries(Object.entries(kind.preset).filter(([field]) => PRESET_FIELDS.includes(field))) };
}

export function presetLink(key) {
  return `/admin/tournaments/new?preset=${encodeURIComponent(key)}`;
}
