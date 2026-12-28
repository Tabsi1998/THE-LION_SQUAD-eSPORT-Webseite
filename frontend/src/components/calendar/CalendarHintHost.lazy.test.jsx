import { act, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { CALENDAR_HINT_EVENT } from "@/lib/calendarHint";

// Abo-Hinweis mit nachgeladenem Kasten (#2650, Review): Solange der Kasten lädt, ist nichts zu sehen - dann merkt ihn der
// Server noch nicht als gesehen, und Escape nimmt ihn nicht unsichtbar weg. Erst wenn er steht, gilt beides.

const apiMock = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(async () => ({ data: {} })) }));
vi.mock("@/lib/api", () => ({ api: apiMock }));

const gate = vi.hoisted(() => {
  let open;
  const promise = new Promise((resolve) => { open = resolve; });
  return { promise, open };
});
vi.mock("./CalendarHintCard", async (importOriginal) => {
  await gate.promise;
  return importOriginal();
});

const { CalendarHintHost } = await import("./CalendarHintHost");

const escape = () => act(() => { window.dispatchEvent(new window.KeyboardEvent("keydown", { key: "Escape" })); });

test("gesehen erst mit sichtbarem Kasten; Escape wirkt erst dann", async () => {
  render(<MemoryRouter><CalendarHintHost /></MemoryRouter>);
  act(() => { window.dispatchEvent(new CustomEvent(CALENDAR_HINT_EVENT)); });
  expect(screen.queryByTestId("calendar-hint")).toBeNull();
  expect(apiMock.post).not.toHaveBeenCalled();
  escape();

  await act(async () => { gate.open(); });
  expect(await screen.findByTestId("calendar-hint")).toBeInTheDocument();
  // „gesehen“ meldet der Kasten in seinem Effekt nach dem Zeichnen - unter Last kommt der erst nach findByTestId.
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/calendar/hint"));
  await act(async () => {});
  escape();
  expect(screen.queryByTestId("calendar-hint")).toBeNull();
});
