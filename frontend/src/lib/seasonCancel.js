// Season absagen (#2607) und Absage zurücknehmen (#2745): die Folgen im Klartext für die Bestätigungsblätter - aus der Vorschau des
// Servers (`…/cancel-plan` bzw. `…/restore-plan`).

const plural = (count, one, many) => `${count} ${count === 1 ? one : many}`;

const STATUS_WORDS = [["submitted", "eingereicht"], ["in_review", "in Prüfung"], ["waitlist", "auf der Warteliste"], ["accepted", "angenommen"]];

/** Die Folgen als Zeilen `{key, text}` - in der Reihenfolge, in der das Absagen sie bewirkt. */
export function cancelConsequences(plan) {
  if (!plan) return [];
  const solo = plan.kind === "solo";
  const lines = [{ key: "window", text: "Die Anmeldung schließt sofort." }];
  if (plan.applications) {
    const parts = STATUS_WORDS.filter(([status]) => plan.applications_by_status?.[status])
      .map(([status, word]) => `${plan.applications_by_status[status]} ${word}`);
    lines.push({ key: "applications", text: `${plural(plan.applications, "offene Anmeldung wird", "offene Anmeldungen werden")} mit deinem Grund abgelehnt${parts.length ? ` (${parts.join(", ")})` : ""}.` });
  } else {
    lines.push({ key: "applications", text: "Es gibt keine offenen Anmeldungen." });
  }
  lines.push({ key: "staffeln", text: plan.staffeln ? `${plural(plan.staffeln, "Staffel steht", "Staffeln stehen")} danach auf „Abgesagt“.` : "Es gibt keine Staffel, die noch abzusagen wäre." });
  if (plan.people) {
    const who = solo ? plural(plan.teams, "Spieler", "Spieler") : `Captain und Vertreter von ${plural(plan.teams, "Co-Team", "Co-Teams")}`;
    lines.push({ key: "people", text: `${plural(plan.people, "Person bekommt", "Personen bekommen")} genau eine Nachricht mit Mail – ${who}.` });
  } else {
    lines.push({ key: "people", text: "Niemand bekommt eine Nachricht – es ist noch niemand angemeldet." });
  }
  if (plan.carried) {
    const from = plan.predecessor?.name ? ` aus ${plan.predecessor.name}` : "";
    lines.push({ key: "carried", text: `${plural(plan.carried, "Co-Team ist", "Co-Teams sind")}${from} übernommen: Ihre Startrechte gelten für die nächste Season weiter.` });
  }
  lines.push({ key: "visible", text: "Die Season bleibt mit Grund und Datum auf der Ligaseite sichtbar." });
  return lines;
}

// ---------------------------------------------------------------- Absage zurücknehmen (#2745, Entscheidung Nr. 310)

const SEASON_WORDS = { draft: "Entwurf", active: "Läuft" };

/** Was das Zurücknehmen bewirkt, als Zeilen `{key, text}` - aus der Vorschau des Servers (`…/restore-plan`). Die Staffeln mit ihrem
 *  Stand zeigt das Blatt als eigene Liste, die Hinweise (`plan.hints`) als Warnung. */
export function restoreConsequences(plan) {
  if (!plan) return [];
  const solo = plan.kind === "solo";
  const word = SEASON_WORDS[plan.status] || "Entwurf";
  // Fortsetzen nach einem Abbruch (Review #2745): Die Season steht schon - es kommt nur noch der Rest.
  const lines = [{ key: "season", text: plan.resume ? `Die Season steht schon wieder auf „${word}“ – jetzt kommt der Rest.`
    : `Die Season steht wieder auf „${word}“ – Grund und Datum der Absage verschwinden von der Ligaseite.` }];
  const staffeln = plan.staffeln?.length || 0;
  lines.push({ key: "staffeln", text: staffeln ? `${plural(staffeln, "Staffel bekommt", "Staffeln bekommen")} ihren Stand von vor der Absage zurück.`
    : "Keine Staffel kommt zurück – es wurde keine mit der Season abgesagt." });
  if (plan.applications) {
    const parts = STATUS_WORDS.filter(([status]) => plan.applications_by_status?.[status])
      .map(([status, word]) => `${plan.applications_by_status[status]} ${word}`);
    lines.push({ key: "applications", text: `${plural(plan.applications, "Anmeldung kommt", "Anmeldungen kommen")} mit ihrem Stand von vorher zurück in den Eingang${parts.length ? ` (${parts.join(", ")})` : ""}.` });
  } else {
    lines.push({ key: "applications", text: "Keine Anmeldung kommt zurück – beim Absagen war keine offen." });
  }
  if (plan.kept_rejected) {
    lines.push({ key: "kept", text: `${plural(plan.kept_rejected, "von Hand abgelehnte Anmeldung bleibt", "von Hand abgelehnte Anmeldungen bleiben")} abgelehnt.` });
  }
  // Review #2745: was ein früheres Zurücknehmen liegen ließ (vergeben, Konto gelöscht) - nicht „von Hand“.
  if (plan.skipped) {
    lines.push({ key: "skipped", text: `${plural(plan.skipped, "Anmeldung blieb", "Anmeldungen blieben")} schon beim letzten Zurücknehmen abgelehnt (vergeben oder Konto gelöscht).` });
  }
  if (plan.people) {
    const who = solo ? plural(plan.teams, "Spieler", "Spieler") : `Captain und Vertreter von ${plural(plan.teams, "Co-Team", "Co-Teams")}`;
    lines.push({ key: "people", text: `${plural(plan.people, "Person bekommt", "Personen bekommen")} genau eine Nachricht mit Mail „Season findet doch statt“ – ${who}.` });
  } else {
    lines.push({ key: "people", text: "Niemand bekommt eine Nachricht – es kommt niemand zurück." });
  }
  lines.push({ key: "dates", text: plan.dates_set ? `In der Nachricht stehen die Termine: ${plan.dates}`
    : "Es steht noch kein neuer Termin fest – die Nachricht sagt „Neue Termine folgen.“ Die Termine setzt du danach im Reiter „Termine“." });
  if (plan.predecessor?.restored) {
    lines.push({ key: "predecessor", text: `${plan.predecessor.name} ist wieder die Vorgänger-Season – ihre Startrechte gelten wieder hier.` });
  }
  return lines;
}

// ---------------------------------------------------------------- Staffel: Absage zurücknehmen (#2766)

const STAFFEL_WORDS = { draft: "Vor dem Start", live: "Spielbetrieb", paused: "Pausiert" };

/** Was das Zurücknehmen der Absage einer einzelnen Staffel bewirkt, als Zeilen `{key, text}` - aus `…/staffeln/<id>/restore-plan`. Die
 *  Hinweise (`plan.hints`) zeigt das Blatt als Warnung. */
export function staffelRestoreConsequences(plan) {
  if (!plan) return [];
  const solo = plan.kind === "solo";
  const word = STAFFEL_WORDS[plan.status] || "Vor dem Start";
  const lines = [];
  if (!plan.resume) {
    lines.push({ key: "status", text: plan.guessed ? `Die Staffel steht danach auf „${word}“ – der Stand von vorher ist nicht festgehalten.`
      : `Die Staffel steht wieder auf „${word}“ wie vor der Absage.` });
    const matches = plan.matches?.fixed || 0;
    lines.push({ key: "matches", text: matches ? `Spielplan, ${plural(matches, "Spiel", "Spiele")} und Ergebnisse bleiben, wie sie sind.`
      : "Die Vorschau des Spielplans bleibt, wie sie ist." });
    const entrants = solo ? plural(plan.registrations, "Spieler", "Spieler") : plural(plan.registrations, "Co-Team", "Co-Teams");
    lines.push({ key: "registrations", text: plan.registrations ? `${entrants} ${plan.registrations === 1 ? "ist" : "sind"} wieder dabei – mit der Zuteilung von vorher.`
      : `Es ${solo ? "ist kein Spieler" : "ist kein Co-Team"} mehr zugeteilt.` });
  }
  lines.push({ key: "people", text: plan.people ? `${plural(plan.people, "Person bekommt", "Personen bekommen")} genau eine Nachricht mit Mail „Staffel findet doch statt“ – ${solo ? "die Spieler selbst" : "alle Spieler der Co-Teams"}, wie bei der Absage.`
    : "Niemand bekommt eine Nachricht – es ist niemand mehr da, der von der Absage betroffen war." });
  return lines;
}
