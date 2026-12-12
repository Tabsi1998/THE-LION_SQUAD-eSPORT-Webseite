import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { runAtTestClock } from "@/testClock";

// Druckansicht des Dienstplans (#2635, Stufe 2): nur für die Leitung, je Bereich auf eigenen Seiten oder je Tag, Telefon nur per
// Häkchen (der Server liefert es dann), Hinweis bei unveröffentlichten Änderungen - auch wenn die Leitung die Event-Seite nicht sieht.
runAtTestClock();

const auth = { can: (area) => area === "club" };
const apiMock = { get: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, resolveMediaUrl: (value) => value, formatRequestError: (_e, fallback) => fallback }));
vi.mock("@/components/tls/BrandedQRCode", () => ({ BrandedQRCode: ({ value }) => <span data-testid="branded-qr-code" data-value={value} /> }));
vi.mock("@/context/AuthContext", () => ({ useOptionalAuth: () => auth }));

const PrintPage = (await import("./PrintPage")).default;

const DAY = { date: "2026-12-12", start: "10:00", end: "22:00", start_at: "2026-12-12T09:00:00Z", end_at: "2026-12-12T21:00:00Z", kind: "event", title: "" };
function duty({ phone = false, pending = false } = {}) {
  return {
    event: { id: "e-1", name: "Winterfest", slug: "winterfest", status: "draft", days: [DAY], start_date: DAY.start_at, end_date: DAY.end_at },
    draft: false, pending, phone, published_at: "2026-11-27T10:00:00Z",
    areas: [
      { id: "a-1", name: "Einlass", place: "Haupteingang", location: null, contact_name: "Lena Leitung", contact_phone: phone ? "+43 660 1234567" : null },
      { id: "a-2", name: "Bar", place: "", location: null, contact_name: null, contact_phone: null },
    ],
    blocks: [
      { id: "s-1", area_id: "a-1", user_id: "anna", kind: "duty", name: "Anna Helferin", event_day: DAY.date, start_at: "2026-12-12T11:00:00Z", end_at: "2026-12-12T15:00:00Z" },
      { id: "s-2", area_id: "a-2", user_id: "ben", kind: "duty", name: "Ben Theke", event_day: DAY.date, start_at: "2026-12-12T15:00:00Z", end_at: "2026-12-12T19:00:00Z" },
    ],
  };
}

function serve(options = {}) {
  apiMock.get.mockImplementation(async (url, config) => {
    if (url === "/events/winterfest") throw Object.assign(new Error("Entwurf"), { response: { status: 404 } });
    if (url === "/admin/events/winterfest/duty/print") return { data: duty({ ...options, phone: Boolean(config?.params?.phone) }) };
    throw Object.assign(new Error("unerwartet"), { response: { status: 404 } });
  });
}

function renderAt(path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes><Route path="/print/events/:slug" element={<PrintPage scope="event" />} /></Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  apiMock.get.mockReset();
  auth.can = (area) => area === "club";
  window.print = vi.fn();
});

test("je Bereich eigene Seiten mit Namen - auch ohne Event-Seite; Telefon erst mit Häkchen", async () => {
  serve();
  renderAt("/print/events/winterfest?teile=dienstplan");
  const sheets = await screen.findAllByTestId("print-sheet-dienstplan");
  expect(sheets).toHaveLength(2);
  expect(sheets[0]).toHaveTextContent("THE LION SQUAD - eSPORTS · Dienstplan · Einlass");
  expect(sheets[0]).toHaveTextContent("Winterfest");
  expect(sheets[0]).toHaveTextContent("Haupteingang · Ansprechperson Lena Leitung");
  expect(sheets[0]).toHaveTextContent("Anna Helferin");
  expect(sheets[0]).not.toHaveTextContent("+43");
  expect(sheets[1]).toHaveTextContent("Dienstplan · Bar");
  expect(screen.getAllByTestId("branded-qr-code")[0].dataset.value).toBe(`${window.location.origin}/events/winterfest/dienst`);
  expect(window.print).not.toHaveBeenCalled();

  fireEvent.click(screen.getByTestId("print-duty-phone"));
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/admin/events/winterfest/duty/print", { params: { phone: true } }));
  expect((await screen.findAllByTestId("print-sheet-dienstplan"))[0]).toHaveTextContent("Lena Leitung, +43 660 1234567");
});

test("je Tag alle Bereiche auf einer Seite und der Hinweis auf unveröffentlichte Änderungen", async () => {
  serve({ pending: true });
  renderAt("/print/events/winterfest?teile=dienstplan&dienst=tag");
  const sheets = await screen.findAllByTestId("print-sheet-dienstplan");
  expect(sheets).toHaveLength(1);
  expect(sheets[0]).toHaveTextContent("Dienstplan · Sa 12. Dezember");
  expect(screen.getByTestId("print-duty-notice")).toHaveTextContent("noch nicht veröffentlicht");
  // Das Blatt selbst trägt es - nicht nur die Werkzeugleiste, die nicht mitgedruckt wird (Review #2635).
  expect(sheets.every((sheet) => within(sheet).queryByTestId("print-flag")?.textContent === "Unveröffentlichte Änderungen")).toBe(true);
});

test("ein Entwurf trägt „Entwurf“ auf jedem Blatt", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/events/winterfest") throw Object.assign(new Error("Entwurf"), { response: { status: 404 } });
    if (url === "/admin/events/winterfest/duty/print") return { data: { ...duty(), draft: true } };
    throw Object.assign(new Error("unerwartet"), { response: { status: 404 } });
  });
  renderAt("/print/events/winterfest?teile=dienstplan");
  const sheets = await screen.findAllByTestId("print-sheet-dienstplan");
  expect(sheets.map((sheet) => within(sheet).getByTestId("print-flag").textContent)).toEqual(["Entwurf – noch nicht veröffentlicht", "Entwurf – noch nicht veröffentlicht"]);
});

test("ohne Recht kein Dienstplan - die Seite fragt den Server gar nicht erst", async () => {
  auth.can = () => false;
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/events/winterfest") return { data: { id: "e-1", slug: "winterfest", name: "Winterfest", start_date: DAY.start_at, end_date: DAY.end_at } };
    throw Object.assign(new Error("unerwartet"), { response: { status: 404 } });
  });
  renderAt("/print/events/winterfest?teile=dienstplan");
  expect(await screen.findByTestId("print-sheet-tagesplan")).toBeInTheDocument();
  expect(screen.queryByTestId("print-part-dienstplan")).toBeNull();
  expect(apiMock.get.mock.calls.map(([url]) => url)).not.toContain("/admin/events/winterfest/duty/print");
});
