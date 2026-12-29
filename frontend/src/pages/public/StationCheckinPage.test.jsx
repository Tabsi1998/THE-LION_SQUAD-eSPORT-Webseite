import { act, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";

// Selbst-Check-in an der Station per QR (#1654): die Seite hinter dem QR-Code meldet einmal „angetreten“, zeigt die
// Aufstellung mit Haken und fragt nach, bis das Spiel läuft. Namen sind erfunden.

const apiMock = { get: vi.fn(), post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatApiError: (value) => value }));
vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/hooks/useDocumentTitle", () => ({ useDocumentTitle: () => {} }));

const { default: StationCheckinPage } = await import("./StationCheckinPage");

const base = { tournament: { id: "t-1", slug: "herbst-cup", title: "Herbst-Cup" }, station_text: "Station 2 · Switch 2", match_id: "m-1", mine: true };
const called = { ...base, state: "called", lineup: [
  { registration_id: "r1", name: "NeonFalke", appeared: true, own: true },
  { registration_id: "r2", name: "PixelPanther", appeared: false, own: false },
] };

function page() {
  return render(
    <MemoryRouter initialEntries={["/tournaments/herbst-cup/antreten/st-2?code=abc"]}>
      <Routes><Route path="/tournaments/:slug/antreten/:stationId" element={<StationCheckinPage />} /></Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  apiMock.get.mockReset();
  apiMock.post.mockReset();
});
afterEach(() => vi.useRealTimers());

test("Scan: einmal „angetreten“, Haken bei mir, dann startet das Spiel und die Seite sagt es", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const vibrate = vi.fn(() => true);
  Object.defineProperty(window.navigator, "vibrate", { value: vibrate, configurable: true });
  apiMock.post.mockResolvedValue({ data: { ok: true, started: false, ...called } });
  apiMock.get.mockResolvedValue({ data: { ...base, state: "running", lineup: called.lineup.map((row) => ({ ...row, appeared: true })) } });
  page();
  expect(await screen.findByTestId("station-checkin-headline")).toHaveTextContent("Es fehlt noch 1.");
  expect(apiMock.post).toHaveBeenCalledTimes(1);
  expect(apiMock.post).toHaveBeenCalledWith("/tournaments/herbst-cup/station-checkin/st-2", { code: "abc" });
  expect(screen.getByTestId("station-checkin-row-r1")).toHaveAttribute("data-appeared", "true");
  expect(screen.getByTestId("station-checkin-row-r2")).not.toHaveAttribute("data-appeared");
  expect(screen.getByTestId("station-checkin-station")).toHaveTextContent("Station 2 · Switch 2");

  // Erst die Effekte laufen lassen (React plant sie über die nachgestellten Timer), dann den Takt abwarten.
  await act(async () => { vi.advanceTimersByTime(0); });
  await act(async () => { vi.advanceTimersByTime(4500); });
  await waitFor(() => expect(screen.getByTestId("station-checkin-headline")).toHaveTextContent("läuft"));
  expect(apiMock.get).toHaveBeenCalledWith("/tournaments/herbst-cup/station-checkin/st-2", { params: { code: "abc" } });
  expect(screen.getByTestId("station-checkin")).toHaveAttribute("data-started", "true");
  expect(apiMock.post).toHaveBeenCalledTimes(1);
  expect(vibrate).toHaveBeenCalled();
});

test("Option aus: die Seite sagt es und fragt nicht weiter", async () => {
  apiMock.post.mockRejectedValue({ response: { data: { detail: "Selbst-Check-in ist bei diesem Turnier aus – bitte bei der Turnierleitung melden." } } });
  page();
  expect(await screen.findByTestId("station-checkin-error")).toHaveTextContent("ist bei diesem Turnier aus");
  expect(apiMock.get).not.toHaveBeenCalled();
});
