import { fireEvent, render, screen } from "@testing-library/react";
import { runAtTestClock } from "@/testClock";
import { DutyGrid } from "./DutyGrid";

// Raster (#2635, Review dritte Runde): Nach Mitternacht eines Tages ohne Nacht legt ein Klick keinen Dienst auf den frühen Morgen
// desselben Tages - die Klickfläche endet um Mitternacht.
runAtTestClock();

const DAY = { date: "2026-06-13", label: "Sa 13. Juni", start: "10:00", end: "23:00", start_at: "2026-06-13T08:00:00Z", end_at: "2026-06-13T21:00:00Z" };
const AREA = { id: "a-1", name: "Einlass", staffing: [] };
const LATE = { id: "s-1", user_id: "u-1", area_id: "a-1", kind: "duty", event_day: DAY.date, start_at: "2026-06-13T20:00:00Z", end_at: "2026-06-14T01:00:00Z",
  minutes: 300, name: "Anna Helferin", state: "new", hints: [] };

test("Klick nach Mitternacht legt nichts an, davor schon", () => {
  const onCreate = vi.fn();
  render(<DutyGrid day={DAY} areas={[AREA]} shifts={[LATE]} coverage={{}} gridMinutes={15} onCreate={onCreate} onEdit={() => {}} />);
  const empty = screen.getByTestId("duty-grid-empty-a-1");
  // 1,6 px je Minute: Die Fläche reicht von 10:00 bis Mitternacht (14 Stunden).
  expect(empty.style.width).toBe(`${14 * 60 * 1.6}px`);
  fireEvent.click(empty, { clientX: 15 * 60 * 1.6 });
  expect(onCreate).not.toHaveBeenCalled();
  fireEvent.click(empty, { clientX: 2 * 60 * 1.6 });
  expect(onCreate).toHaveBeenCalledWith(expect.objectContaining({ event_day: "2026-06-13", start: "12:00", end: "16:00" }));
});
