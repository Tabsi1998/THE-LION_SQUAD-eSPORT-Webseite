import { FAQ_TOPICS, faqQuestions, filterFaq } from "./adminFaq";
import { SETUP_GUIDES } from "./setupGuides";

// Jede Frage hat Antwort, Weg in den Admin und - wenn genannt - eine vorhandene Anleitung; Schlüssel sind eindeutig.
test("Fragen sind vollständig, Wege zeigen in den Admin, Anleitungen gibt es", () => {
  const questions = faqQuestions();
  expect(questions.length).toBeGreaterThan(40);
  const keys = questions.map((q) => q.key);
  expect(new Set(keys).size).toBe(keys.length);
  for (const question of questions) {
    expect(question.q.endsWith("?")).toBe(true);
    expect(question.a.length).toBeGreaterThan(20);
    expect(question.to.startsWith("/")).toBe(true);
    expect(question.label.length).toBeGreaterThan(3);
    if (question.guide) expect(SETUP_GUIDES[question.guide]).toBeTruthy();
  }
  expect(FAQ_TOPICS.map((topic) => topic.key)).toEqual(["verein", "mitglieder", "dolibarr", "esports", "discord", "email", "konten", "content", "app", "betrieb"]);
});

test("die Webhook-Frage zeigt den Weg, den es gibt: Signierter Webhook unter Verbindung (#2131)", () => {
  const question = faqQuestions().find((row) => row.key === "webhook");
  expect(question.a).toContain("Signierter Webhook");
  expect(question.label).toContain("Signierter Webhook");
  expect(question.a).not.toContain("Adresse erzeugen");
});

test("die Suche findet über Frage, Antwort und Weg - alle Wörter müssen passen", () => {
  expect(filterFaq("").length).toBe(FAQ_TOPICS.length);
  const hit = filterFaq("Webhook dolibarr");
  expect(hit.map((topic) => topic.key)).toEqual(["dolibarr"]);
  expect(hit[0].questions.map((q) => q.key)).toContain("webhook");
  expect(hit[0].questions.map((q) => q.key)).not.toContain("turnier");
  expect(filterFaq("Steuersätze")[0].questions[0].key).toBe("rechnungen");
  expect(filterFaq("gibt es nicht xyz")).toEqual([]);
});

// #2539: Das Los auf mehrere Staffeln ist erklärt - in der FAQ und als Schritt-für-Schritt-Anleitung, mit „Vorgeschlagene Staffeln anlegen“.
test("die Frage nach dem Los führt in den Reiter „Anmeldung und Kader“ und hat eine Anleitung", () => {
  const question = filterFaq("Staffeln auslosen")[0].questions.find((row) => row.key === "liga_los");
  expect(question.to).toBe("/admin/leagues");
  expect(question.a).toContain("Anmeldung und Kader");
  expect(question.a).toContain("Vorschau");
  expect(question.guide).toBe("liga_los");
  const guide = SETUP_GUIDES.liga_los;
  expect(guide.where.to).toMatch(/^\/admin\/leagues/);
  expect(guide.steps.length).toBeGreaterThan(3);
  const text = guide.steps.map((step) => step.text).join(" ");
  for (const part of ["Vorgeschlagene Staffeln anlegen", "Auslosen", "Seed", "Grund", "zuteilen"]) expect(text).toContain(part);
});

// Paket D (#2262): Wer eine Staffel sucht, findet den Weg über Liga - nicht über die Turnierliste.
test("die Frage nach der Staffel führt auf die Liga und nennt die Staffel-Seite", () => {
  const question = filterFaq("Staffel bediene")[0].questions.find((row) => row.key === "staffel");
  expect(question.to).toBe("/admin/leagues");
  expect(question.a).toContain("Staffel öffnen");
  expect(question.a).not.toMatch(/Turnierverwaltung/);
});
