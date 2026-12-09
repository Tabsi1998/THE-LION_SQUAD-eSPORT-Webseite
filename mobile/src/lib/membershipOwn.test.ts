import { applicationCard, canDeclareSimpleExit, simpleExitLine } from "./membershipOwn";

// Eigene Mitgliedschaft ohne Dolibarr (#2173 Teil 2, wie im Web aus #2125).

test("der erklärte Austritt in einem Satz, mit und ohne Wunschtermin", () => {
  expect(simpleExitLine(null)).toBe("");
  expect(simpleExitLine({ declared_at: null })).toBe("");
  expect(simpleExitLine({ declared_at: "2026-12-01T09:00:00Z" })).toBe("Austritt erklärt am 01.12.2026.");
  expect(simpleExitLine({ declared_at: "2026-12-01T09:00:00Z", wished_last_day: "2026-12-31" })).toBe("Austritt erklärt am 01.12.2026, Wunschtermin 31.12.2026.");
});

test("einfacher Austritt nur für laufende Mitgliedschaften, die Dolibarr nicht führt", () => {
  expect(canDeclareSimpleExit("active", false)).toBe(true);
  expect(canDeclareSimpleExit("honorary", undefined)).toBe(true);
  expect(canDeclareSimpleExit("active", true)).toBe(false);
  for (const status of ["none", "inactive", "former", "blocked", "pending"]) expect(canDeclareSimpleExit(status, false)).toBe(false);
});

test("Antrag: Zurückziehen nur, solange der Verein nicht entschieden hat", () => {
  expect(applicationCard(null)).toBeNull();
  expect(applicationCard({ status: "submitting" })).toMatchObject({ title: "Antrag wird übermittelt", canWithdraw: true });
  expect(applicationCard({ status: "pending", created_at: "2026-12-02T10:00:00Z" })).toMatchObject({
    title: "Antrag eingegangen", canWithdraw: true, body: "Eingereicht am 02.12.2026. Du erhältst eine E-Mail, sobald entschieden ist.",
  });
  expect(applicationCard({ status: "pending", coupled: true, dolibarr: { application_status: "in_review" } })).toMatchObject({ title: "Antrag in Prüfung", canWithdraw: true });
  expect(applicationCard({ status: "withdrawn" })).toMatchObject({ title: "Antrag zurückgezogen", canWithdraw: false });
  // Entschiedenes steht im Mitgliedsstatus, nicht als zweite Karte.
  for (const status of ["approved", "rejected", "failed"]) expect(applicationCard({ status })).toBeNull();
});
