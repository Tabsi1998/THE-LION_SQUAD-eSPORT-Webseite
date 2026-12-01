import { fireEvent, render, screen, within } from "@testing-library/react";
import { runAtTestClock } from "@/testClock";

// „Schicht-Wünsche abfragen“ (#2718, Review): „heute“ ist der Wiener Tag (kurz nach Mitternacht in Wien ist in UTC noch gestern), und
// mehr als 300 Personen sagt das Blatt schon vor dem Senden.
runAtTestClock("2026-12-01T23:30:00Z");

const apiMock = { get: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (err, fallback) => fallback, resolveMediaUrl: (url) => url }));

const { DutyWishAskSheet } = await import("./DutyShiftsPanel");

const DAYS = [{ date: "2026-12-12", start: "10:00", end: "22:00", key: "event:1", kind: "event", title: "" }];
const VIEW = { event: { id: "e-1", days: DAYS }, roster: { shift_defs: [] }, shifts: [] };

test("die Frist beginnt am Wiener Tag, mehr als 300 Personen gibt eine Warnung", async () => {
  apiMock.get.mockResolvedValue({ data: { sources: [{ event_id: "e-0", name: "Großes Fest", people: 320 }] } });
  render(<DutyWishAskSheet view={VIEW} onClose={() => {}} onSave={async () => null} />);
  const sheet = screen.getByTestId("duty-ask-sheet");
  expect(within(sheet).getByTestId("duty-ask-deadline")).toHaveAttribute("min", "2026-12-02");
  expect(within(sheet).queryByTestId("duty-ask-limit")).toBeNull();
  fireEvent.change(await within(sheet).findByTestId("duty-ask-source"), { target: { value: "e-0" } });
  expect(within(sheet).getByTestId("duty-ask-limit")).toHaveTextContent("Höchstens 300 Personen je Abfrage");
});
