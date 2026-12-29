import { render, screen } from "@testing-library/react";
import { PollForm, emptyPollForm, formToPoll, pollFormError, pollFormFromPlans, pollFormFromPoll, reminderHint } from "./EventPollsPanel";

// Abstimmung über die Ort-Pläne (#2612/#2613, Review-Befund 10): lange Plan-Namen werden zur Antwort gekürzt statt mit
// 400 abgelehnt; die Maske prüft die Länge selbst.

test("lange Plan-Namen: die Antwort wird auf 80 Zeichen gekürzt, mit …", () => {
  const long = "Rodelbahn ".repeat(12).trim();
  const form = pollFormFromPlans([{ key: "plan-a", label: "Plan A", name: long }, { key: "plan-b", label: "Plan B", name: "Vereinsheim" }]);
  expect(form.options[0].label.length).toBe(80);
  expect(form.options[0].label.endsWith("…")).toBe(true);
  expect(form.options[0].label.startsWith("Plan A: Rodelbahn")).toBe(true);
  expect(form.options[1]).toEqual({ code: "plan-b", label: "Plan B: Vereinsheim" });
  expect(pollFormError(form)).toBe("");
});

test("die Maske meldet zu lange Antworten selbst", () => {
  const form = { ...emptyPollForm(), question: "Wohin?", options: [{ code: "", label: "x".repeat(81) }, { code: "", label: "Garten" }] };
  expect(pollFormError(form)).toBe("Antwort 1: höchstens 80 Zeichen.");
});

test("wer abstimmt (#2615): Vorgabe nur Angemeldete, Begleitpersonen auf Wunsch - geht so an den Server", () => {
  expect(emptyPollForm().voters).toBe("registered");
  const form = { ...emptyPollForm(), question: "Garage oder Garten?", options: [{ code: "", label: "Garage" }, { code: "", label: "Garten" }], voters: "with_companions" };
  expect(formToPoll(form).voters).toBe("with_companions");
  expect(pollFormFromPoll({ question: "Q?", options: [], voters: "with_companions" }).voters).toBe("with_companions");
  expect(pollFormFromPoll({ question: "Q?", options: [] }).voters).toBe("registered");
});

test("Erinnerung vor der Frist (#2618): Vorgabe 1 Tag, 0 schaltet ab, geht so an den Server", () => {
  expect(emptyPollForm().reminder_hours).toBe(24);
  const form = { ...emptyPollForm(), question: "Garage oder Garten?", options: [{ code: "", label: "Garage" }, { code: "", label: "Garten" }] };
  expect(formToPoll(form).reminder_hours).toBe(24);
  expect(formToPoll({ ...form, reminder_hours: 0 }).reminder_hours).toBe(0);
  expect(formToPoll({ ...form, reminder_hours: "6" }).reminder_hours).toBe(6);
  expect(pollFormFromPoll({ question: "Q?", options: [], reminder_hours: 3 }).reminder_hours).toBe(3);
  expect(pollFormFromPoll({ question: "Q?", options: [], reminder_hours: 0 }).reminder_hours).toBe(0);
  // Ältere Abstimmungen ohne Feld: die Vorgabe.
  expect(pollFormFromPoll({ question: "Q?", options: [] }).reminder_hours).toBe(24);
});

test("Erinnerung: der Satz darunter sagt, wem sie geht oder warum nicht", () => {
  const now = new Date("2026-12-20T10:00:00Z");
  expect(reminderHint({ closes_at: "" , reminder_hours: 24 }, null, now)).toBe("Nur mit Frist.");
  expect(reminderHint({ closes_at: "2026-12-23T18:00", reminder_hours: 0 }, null, now)).toBe("Niemand wird vor der Frist erinnert.");
  expect(reminderHint({ closes_at: "2026-12-23T18:00", reminder_hours: 24 }, null, now)).toMatch(/noch nicht abgestimmt haben – je Person einmal/);
  expect(reminderHint({ closes_at: "2026-12-23T18:00", reminder_hours: 24 }, "2026-12-22T17:00:00Z", now))
    .toBe("Ist am Di 22. Dezember · 18:00 hinausgegangen – je Person nur einmal.");
});
// Live-Abstimmung (#1670, Review): Nach dem Ende steht fest, wer hinter einer Antwort steht - das Abzeichen hängt daran.
const livePoll = {
  question: "Publikumsliebling?", audience: "crowd_favourite", max_choices: 1, results_visibility: "live", reminder_hours: 0,
  options: [{ code: "o1", label: "Team Nord" }, { code: "o2", label: "Team Süd" }],
  option_people: { o1: { user_id: "u-nord", name: "Spieler Nord" } },
};

test("Live-Abstimmung: die Person einer Antwort geht mit an den Server", () => {
  const body = formToPoll(pollFormFromPoll(livePoll));
  expect(body.options.map((option) => option.user_id)).toEqual(["u-nord", null]);
});

test("Live-Abstimmung beendet: die Person lässt sich nicht mehr wechseln oder entfernen", async () => {
  await render(<PollForm initial={pollFormFromPoll(livePoll)} onCancel={() => {}} onSubmit={() => {}} busy={false} closed />);
  expect(screen.getByTestId("event-poll-option-0-person-selected")).toHaveTextContent("Spieler Nord");
  expect(screen.queryByTestId("event-poll-option-0-person-clear")).toBeNull();
  expect(screen.getByTestId("event-poll-option-1-person").querySelector("input")).toBeDisabled();
});

test("Live-Abstimmung läuft: die Person lässt sich noch ändern", async () => {
  await render(<PollForm initial={pollFormFromPoll(livePoll)} onCancel={() => {}} onSubmit={() => {}} busy={false} />);
  expect(screen.getByTestId("event-poll-option-0-person-clear")).toBeInTheDocument();
  expect(screen.getByTestId("event-poll-option-1-person").querySelector("input")).not.toBeDisabled();
});
