import { render, screen, waitFor, within } from "@testing-library/react";

// Reiter „Anmeldung und Kader“ (#2539): Die Sprungleiste zeigt nur Ziele, die es gibt - ein Abschnitt ohne Inhalt (kein Los, keine
// Nachmeldungen, leere Kaderübersicht) steht nicht in der Leiste. Die Abschnitte selbst sind hier Platzhalter.

const shown = { draw: false, late: false, roster: false };
vi.mock("./SeasonApplicationsPanel", () => ({ SeasonApplicationsPanel: () => <div id="anmeldungen">Eingang</div> }));
vi.mock("./SeasonStartRightsPanel", () => ({ SeasonStartRightsPanel: () => <div id="startrechte">Startrechte</div> }));
vi.mock("./SeasonDrawPanel", () => ({ SeasonDrawPanel: () => (shown.draw ? <div id="auslosung">Los</div> : null) }));
vi.mock("./SeasonLateEntriesPanel", () => ({ SeasonLateEntriesPanel: () => (shown.late ? <div id="nachmeldungen">Nachmeldungen</div> : null) }));
vi.mock("./SeasonRosterPanel", () => ({ SeasonRosterPanel: () => (shown.roster ? <p>Kader</p> : null) }));
const { SeasonEntryTab } = await import("./SeasonEntryTab");

const props = { seasonId: "s1", season: { id: "s1", updated_at: "x" }, form: {}, set: vi.fn(), canSeason: false, canApplications: true, canRoster: true,
  formProps: {}, onJump: vi.fn() };

const jumpLabels = () => within(screen.getByTestId("season-entry-jumps")).getAllByRole("button").map((button) => button.textContent);

beforeEach(() => {
  Object.assign(shown, { draw: false, late: false, roster: false });
});

test("leere Ziele stehen nicht in der Sprungleiste (#2539)", async () => {
  render(<SeasonEntryTab {...props} />);
  await waitFor(() => expect(jumpLabels()).toEqual(["Eingang", "Startrechte"]));
});

test("mit Los, Nachmeldungen und Kader stehen alle Ziele da", async () => {
  Object.assign(shown, { draw: true, late: true, roster: true });
  render(<SeasonEntryTab {...props} />);
  await waitFor(() => expect(jumpLabels()).toEqual(["Eingang", "Startrechte", "Staffeln auslosen", "Nachmeldungen", "Kaderübersicht"]));
});
