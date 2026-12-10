import { render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { dutyBoard } from "../../../e2e/fixtures/tvDuty.mjs";

// TV „Wer ist gerade wo“ (#2635, Stufe 4, Teil 5): je Bereich, wer gerade Dienst hat, Pause macht oder als Nächstes kommt - nur mit
// dem Anzeige-Schlüssel im Link. Ohne gültigen Schlüssel „gilt nicht mehr“, mit ausgeschaltetem Schalter der Satz vom Server.

const apiMock = { get: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, resolveMediaUrl: (value) => value }));
vi.mock("@/components/tls/BrandedQRCode", () => ({ BrandedQRCode: ({ value }) => <span data-testid="branded-qr-code" data-value={value} /> }));
vi.mock("@/components/tls/Logo", () => ({ MascotBadge: () => <span data-testid="mascot" /> }));

const EventDutyTVPage = (await import("./EventDutyTVPage")).default;

function serve(answer) {
  apiMock.get.mockImplementation(async (url, options) => {
    if (url === "/tv/settings") return { data: { settings: {} } };
    if (url === "/events/herbstfest/display/dienst") return answer(options);
    return { data: [] };
  });
}

function renderAt(path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes><Route path="/display/event/:id/dienst" element={<EventDutyTVPage />} /></Routes>
    </MemoryRouter>,
  );
}

const refuse = (status, detail) => { throw Object.assign(new Error("nein"), { response: { status, data: { detail } } }); };

beforeEach(() => apiMock.get.mockReset());

test("je Bereich: jetzt im Dienst, Pause, als Nächstes, Ort und Ansprechperson - mit dem Schlüssel aus dem Link", async () => {
  serve(() => ({ data: dutyBoard() }));
  await renderAt("/display/event/herbstfest/dienst?key=geheim");
  expect(await screen.findByTestId("event-duty-tv")).toHaveTextContent("Wer ist gerade wo");
  expect(apiMock.get).toHaveBeenCalledWith("/events/herbstfest/display/dienst", { params: { key: "geheim" } });
  const bar = screen.getByTestId("tv-duty-area-a-bar");
  expect(within(bar).getByTestId("tv-duty-now-a-bar")).toHaveTextContent("Anna Beispielbis 16:00");
  expect(within(bar).getByTestId("tv-duty-break-a-bar")).toHaveTextContent("Cleo Probebis 14:30");
  expect(within(bar).getByTestId("tv-duty-next-a-bar")).toHaveTextContent("Emil Neuab 16:00");
  expect(bar).toHaveTextContent("Stadthalle · Foyer links");
  expect(bar).toHaveTextContent("Ansprechperson: Dora Kontakt");
  expect(screen.getByTestId("tv-duty-area-a-auf")).toHaveTextContent("Gerade niemand eingeteilt");
  expect(screen.getByTestId("tv-header")).toHaveTextContent("2 im Dienst");
  expect(screen.getByTestId("branded-qr-code").dataset.value).toMatch(/\/events\/herbstfest\/dienst$/);
});

test("mehr als vier Namen: der Rest als Zahl; mehr als sechs Bereiche blättern", async () => {
  serve(() => ({ data: dutyBoard({ worst: true, areas: 8 }) }));
  await renderAt("/display/event/herbstfest/dienst?key=geheim");
  expect(await screen.findByTestId("tv-duty-page")).toHaveTextContent("Seite 1/2");
  expect(screen.getByTestId("tv-duty-grid").children).toHaveLength(4);
  expect(screen.getByTestId("tv-duty-now-a-0")).toHaveTextContent("+ 3 weitere");
});

test("ohne Schlüssel keine Abfrage, falscher Schlüssel „gilt nicht mehr“", async () => {
  serve(() => refuse(403, "Dieser TV-Link gilt nicht mehr."));
  await renderAt("/display/event/herbstfest/dienst");
  expect(await screen.findByTestId("tv-key-refused")).toBeInTheDocument();
  expect(apiMock.get.mock.calls.filter(([url]) => url.includes("/display/dienst"))).toHaveLength(0);

  await renderAt("/display/event/herbstfest/dienst?key=falsch");
  expect((await screen.findAllByTestId("tv-key-refused")).length).toBeGreaterThan(0);
});

test("Schalter aus: der Satz vom Server", async () => {
  serve(() => refuse(404, "Die TV-Ansicht des Dienstplans ist ausgeschaltet."));
  await renderAt("/display/event/herbstfest/dienst?key=geheim");
  expect(await screen.findByTestId("tv-duty-off-text")).toHaveTextContent("Die TV-Ansicht des Dienstplans ist ausgeschaltet.");
});
