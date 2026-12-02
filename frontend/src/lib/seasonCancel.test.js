import { describe, expect, it } from "vitest";
import { cancelConsequences, restoreConsequences, staffelRestoreConsequences } from "./seasonCancel";
import { SEASON_STATUS_OPTIONS, SEASON_STATUS_TEXT, isCancelledSeason } from "./league";
import { STATUS_EFFECT, seasonPhases } from "./seasonTabs";

const PLAN = {
  can_cancel: true, kind: "team", applications: 4, applications_by_status: { submitted: 1, in_review: 1, waitlist: 1, accepted: 1 },
  staffeln: 2, people: 8, teams: 4, carried: 0, predecessor: null,
};

describe("cancelConsequences (#2607)", () => {
  it("lists every consequence in the order the cancel does it", () => {
    const lines = cancelConsequences(PLAN);
    expect(lines.map((line) => line.key)).toEqual(["window", "applications", "staffeln", "people", "visible"]);
    expect(lines[1].text).toBe("4 offene Anmeldungen werden mit deinem Grund abgelehnt (1 eingereicht, 1 in Prüfung, 1 auf der Warteliste, 1 angenommen).");
    expect(lines[2].text).toBe("2 Staffeln stehen danach auf „Abgesagt“.");
    expect(lines[3].text).toBe("8 Personen bekommen genau eine Nachricht mit Mail – Captain und Vertreter von 4 Co-Teams.");
  });

  it("speaks of one and of players in a solo league", () => {
    const lines = cancelConsequences({ ...PLAN, kind: "solo", applications: 1, applications_by_status: { submitted: 1 }, staffeln: 1, people: 1, teams: 1 });
    expect(lines[1].text).toBe("1 offene Anmeldung wird mit deinem Grund abgelehnt (1 eingereicht).");
    expect(lines[2].text).toBe("1 Staffel steht danach auf „Abgesagt“.");
    expect(lines[3].text).toBe("1 Person bekommt genau eine Nachricht mit Mail – 1 Spieler.");
  });

  it("names carried teams and that their start rights stay", () => {
    const lines = cancelConsequences({ ...PLAN, carried: 3, predecessor: { id: "s1", name: "Season 1" } });
    expect(lines.find((line) => line.key === "carried").text).toBe("3 Co-Teams sind aus Season 1 übernommen: Ihre Startrechte gelten für die nächste Season weiter.");
  });

  it("says plainly when nobody is in yet", () => {
    const lines = cancelConsequences({ ...PLAN, applications: 0, applications_by_status: {}, staffeln: 0, people: 0, teams: 0 });
    expect(lines.map((line) => line.text)).toContain("Niemand bekommt eine Nachricht – es ist noch niemand angemeldet.");
    expect(lines.map((line) => line.text)).toContain("Es gibt keine offenen Anmeldungen.");
  });

  it("returns nothing without a plan", () => {
    expect(cancelConsequences(null)).toEqual([]);
  });
});

const RESTORE_PLAN = {
  can_restore: true, kind: "team", status: "draft", staffeln: [{ id: "t1", name: "Staffel A", status: "draft", guessed: false }],
  applications: 4, applications_by_status: { submitted: 1, in_review: 1, waitlist: 1, accepted: 1 }, kept_rejected: 1, people: 8, teams: 4,
  predecessor: null, dates: "Neue Termine folgen.", dates_set: false, hints: [],
};

describe("restoreConsequences (#2745)", () => {
  it("lists what comes back, who hears it and what the message says about dates", () => {
    const lines = restoreConsequences(RESTORE_PLAN);
    expect(lines.map((line) => line.key)).toEqual(["season", "staffeln", "applications", "kept", "people", "dates"]);
    expect(lines[0].text).toBe("Die Season steht wieder auf „Entwurf“ – Grund und Datum der Absage verschwinden von der Ligaseite.");
    expect(lines[1].text).toBe("1 Staffel bekommt ihren Stand von vor der Absage zurück.");
    expect(lines[2].text).toBe("4 Anmeldungen kommen mit ihrem Stand von vorher zurück in den Eingang (1 eingereicht, 1 in Prüfung, 1 auf der Warteliste, 1 angenommen).");
    expect(lines[3].text).toBe("1 von Hand abgelehnte Anmeldung bleibt abgelehnt.");
    expect(lines[4].text).toBe("8 Personen bekommen genau eine Nachricht mit Mail „Season findet doch statt“ – Captain und Vertreter von 4 Co-Teams.");
    expect(lines[5].text).toContain("„Neue Termine folgen.“");
  });

  it("names dates that are already set and a predecessor that comes back", () => {
    const lines = restoreConsequences({ ...RESTORE_PLAN, dates: "Start: Sa 9. Jänner.", dates_set: true, predecessor: { id: "s1", name: "Season 1", restored: true } });
    expect(lines.find((line) => line.key === "dates").text).toBe("In der Nachricht stehen die Termine: Start: Sa 9. Jänner.");
    expect(lines.find((line) => line.key === "predecessor").text).toBe("Season 1 ist wieder die Vorgänger-Season – ihre Startrechte gelten wieder hier.");
  });

  it("speaks of players in a solo league and says plainly when nothing comes back", () => {
    const solo = restoreConsequences({ ...RESTORE_PLAN, kind: "solo", applications: 1, applications_by_status: { accepted: 1 }, kept_rejected: 0, people: 1, teams: 1 });
    expect(solo.find((line) => line.key === "people").text).toBe("1 Person bekommt genau eine Nachricht mit Mail „Season findet doch statt“ – 1 Spieler.");
    expect(solo.find((line) => line.key === "kept")).toBeUndefined();
    const empty = restoreConsequences({ ...RESTORE_PLAN, staffeln: [], applications: 0, applications_by_status: {}, kept_rejected: 0, people: 0, teams: 0 });
    expect(empty.map((line) => line.text)).toEqual(expect.arrayContaining([
      "Keine Staffel kommt zurück – es wurde keine mit der Season abgesagt.",
      "Keine Anmeldung kommt zurück – beim Absagen war keine offen.",
      "Niemand bekommt eine Nachricht – es kommt niemand zurück.",
    ]));
  });

  it("returns nothing without a plan", () => {
    expect(restoreConsequences(null)).toEqual([]);
  });

  it("says the season already stands when a broken restore is resumed", () => {
    const lines = restoreConsequences({ ...RESTORE_PLAN, resume: true });
    expect(lines[0].text).toBe("Die Season steht schon wieder auf „Entwurf“ – jetzt kommt der Rest.");
  });

  it("counts what an earlier restore left behind apart from hand-rejected ones", () => {
    const lines = restoreConsequences({ ...RESTORE_PLAN, kept_rejected: 1, skipped: 2 });
    expect(lines.find((line) => line.key === "kept").text).toBe("1 von Hand abgelehnte Anmeldung bleibt abgelehnt.");
    expect(lines.find((line) => line.key === "skipped").text).toBe("2 Anmeldungen blieben schon beim letzten Zurücknehmen abgelehnt (vergeben oder Konto gelöscht).");
  });
});

describe("cancelled season status (#2607)", () => {
  it("is shown but never offered as a choice", () => {
    expect(SEASON_STATUS_TEXT.cancelled).toBe("Abgesagt");
    expect(SEASON_STATUS_OPTIONS.map(([value]) => value)).not.toContain("cancelled");
    expect(STATUS_EFFECT.cancelled).toContain("„Absage zurücknehmen“");
    expect(STATUS_EFFECT.cancelled).not.toContain("Zurücknehmen geht nicht");
    expect(isCancelledSeason({ status: "cancelled" })).toBe(true);
    expect(isCancelledSeason({ status: "draft" })).toBe(false);
    expect(isCancelledSeason(null)).toBe(false);
  });

  it("closes the phase bar like a finished season, even before the start", () => {
    const steps = seasonPhases({ season: { status: "cancelled", start_date: "2030-01-01T00:00:00Z" }, now: new Date("2026-11-28T12:00:00Z") });
    const last = steps.at(-1);
    expect(last.state).toBe("current");
    expect(last.when).toBe("abgesagt");
    expect(last.note).toContain("ohne Endstand");
  });

  it("marks what never happened as skipped, not as done", () => {
    const season = { status: "cancelled", start_date: "2026-12-07T23:00:00Z", application_opens_at: "2026-11-01T00:00:00Z",
      application_closes_at: "2026-11-27T23:00:00Z", cancelled_at: "2026-11-28T10:30:00Z" };
    const states = Object.fromEntries(seasonPhases({ season, now: new Date("2026-11-28T12:00:00Z") }).map((step) => [step.key, step.state]));
    expect(states).toEqual({ vorbereitung: "done", anmeldung: "done", einteilung: "done", spielbetrieb: "skipped", abschluss: "current" });
    const early = Object.fromEntries(seasonPhases({ season: { ...season, cancelled_at: "2026-11-10T10:00:00Z" }, now: new Date("2026-11-28T12:00:00Z") })
      .map((step) => [step.key, step.state]));
    expect(early).toEqual({ vorbereitung: "done", anmeldung: "done", einteilung: "skipped", spielbetrieb: "skipped", abschluss: "current" });
  });
});

describe("staffelRestoreConsequences (#2766)", () => {
  const STAFFEL_PLAN = { can_restore: true, kind: "team", status: "draft", guessed: false, registrations: 1, people: 3, matches: { fixed: 0, open: 0 } };

  it("names the state from before, the preview, who is back and who hears it", () => {
    const lines = staffelRestoreConsequences(STAFFEL_PLAN);
    expect(lines.map((line) => line.key)).toEqual(["status", "matches", "registrations", "people"]);
    expect(lines[0].text).toBe("Die Staffel steht wieder auf „Vor dem Start“ wie vor der Absage.");
    expect(lines[1].text).toBe("Die Vorschau des Spielplans bleibt, wie sie ist.");
    expect(lines[2].text).toBe("1 Co-Team ist wieder dabei – mit der Zuteilung von vorher.");
    expect(lines[3].text).toContain("3 Personen bekommen genau eine Nachricht");
  });

  it("says when the state is guessed, keeps games after the start and speaks of players in a solo league", () => {
    const lines = staffelRestoreConsequences({ ...STAFFEL_PLAN, kind: "solo", status: "paused", guessed: true, registrations: 2, people: 1,
      matches: { fixed: 1, open: 1 } });
    expect(lines[0].text).toContain("„Pausiert“ – der Stand von vorher ist nicht festgehalten");
    expect(lines[1].text).toBe("Spielplan, 1 Spiel und Ergebnisse bleiben, wie sie sind.");
    expect(lines[2].text).toBe("2 Spieler sind wieder dabei – mit der Zuteilung von vorher.");
    expect(lines[3].text).toContain("1 Person bekommt");
    expect(lines[3].text).toContain("die Spieler selbst");
  });

  it("resumes with the message only and never invents lines without a plan", () => {
    expect(staffelRestoreConsequences({ ...STAFFEL_PLAN, resume: true }).map((line) => line.key)).toEqual(["people"]);
    expect(staffelRestoreConsequences(null)).toEqual([]);
  });
});