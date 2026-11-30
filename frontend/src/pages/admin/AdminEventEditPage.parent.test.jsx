import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";

// „Gehört zu Event“ (#2663) in der Bearbeiten-Seite: Auswahl mit Suche, nur andere Events ohne Kette und ohne archivierte,
// Speichern schickt nur die Änderung, „keins“ löst den Bezug, und ein Haupt-Event zeigt seine Unter-Events statt der Wahl.

const apiMock = { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (err, fallback) => err?.response?.data?.detail || fallback, resolveMediaUrl: (url) => url }));
vi.mock("@/components/tls/AdminLayout", () => ({ AdminLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/components/tls/DiscordPreview", () => ({ DiscordPreview: () => null }));
vi.mock("@/components/tls/SharePreviewToggle", () => ({ SharePreviewToggle: () => null }));
vi.mock("@/components/tls/ImageUpload", () => ({ ImageUpload: () => null }));
vi.mock("@/components/tls/MarkdownEditor", () => ({ MarkdownEditor: ({ testId }) => <textarea data-testid={testId} readOnly /> }));
vi.mock("@/components/tls/AccessLinksPanel", () => ({ AccessLinksPanel: () => null }));
vi.mock("@/components/tls/EventBillingSection", () => ({ EventBillingSection: () => null }));
vi.mock("@/components/tls/RichContent", () => ({ appendEmbedToken: (text) => text }));
vi.mock("@/context/AuthContext", () => ({ useAuth: () => ({ can: () => false }) }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() } }));
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => vi.fn(async () => false) }));

const AdminEventEditPage = (await import("./AdminEventEditPage")).default;

const META = {
  types: [{ k: "general", l: "Allgemein" }],
  statuses: [{ k: "scheduled", l: "Angekündigt" }],
  visibilities: [{ k: "public", l: "Öffentlich" }, { k: "members", l: "Nur Vereinsmitglieder" }],
};
const LAN = {
  id: "ev-lan", name: "Aussteller-LAN", slug: "aussteller-lan", status: "scheduled", event_type: "general", visibility: "members",
  start_date: "2030-04-12T18:00:00Z", parent_event: null, sub_events: [],
};
const LIST = [
  { id: "ev-lan", name: "Aussteller-LAN", status: "scheduled" },
  { id: "ev-messe", name: "Frühjahrsmesse", slug: "fruehjahrsmesse", status: "scheduled", start_date: "2030-04-10T08:00:00Z" },
  { id: "ev-kind", name: "Schon ein Unter-Event", status: "scheduled", parent_event_id: "ev-messe" },
  { id: "ev-alt", name: "Archivierte Messe", status: "archived" },
  { id: "ev-entwurf", name: "Sommerfest", status: "draft" },
];

function serve(event) {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/events/meta") return { data: META };
    if (url === `/admin/events/${event.id}`) return { data: event };
    if (url === "/events") return { data: LIST };
    return { data: [] };
  });
}

function renderPage(id) {
  return render(
    <MemoryRouter initialEntries={[`/admin/events/${id}`]}>
      <Routes>
        <Route path="/admin/events" element={<div data-testid="events-list" />} />
        <Route path="/admin/events/:id" element={<AdminEventEditPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  apiMock.get.mockReset();
  apiMock.patch.mockReset();
  apiMock.patch.mockResolvedValue({ data: {} });
});

describe("Gehört zu Event", () => {
  it("bietet nur andere Events ohne Kette und ohne archivierte an", async () => {
    serve(LAN);
    renderPage("ev-lan");
    const section = await screen.findByTestId("event-parent");
    await within(section).findByTestId("event-parent-option-ev-messe");
    expect(within(section).queryByTestId("event-parent-option-ev-lan")).toBeNull();
    expect(within(section).queryByTestId("event-parent-option-ev-kind")).toBeNull();
    expect(within(section).queryByTestId("event-parent-option-ev-alt")).toBeNull();
    expect(within(section).getByTestId("event-parent-option-ev-entwurf")).toHaveTextContent("Entwurf");
    expect(within(section).getByTestId("event-parent-current")).toHaveTextContent("Gehört zu keinem Event.");
  });

  it("speichert die Wahl und löst sie mit „keins“ wieder", async () => {
    serve(LAN);
    renderPage("ev-lan");
    const option = await screen.findByTestId("event-parent-option-ev-messe");
    fireEvent.click(within(option).getByRole("radio"));
    expect(screen.getByTestId("event-parent-current")).toHaveTextContent("Gehört zu Frühjahrsmesse");
    fireEvent.click(screen.getByTestId("event-save"));
    await waitFor(() => expect(apiMock.patch).toHaveBeenCalledTimes(1));
    expect(apiMock.patch.mock.calls[0][1]).toEqual({ parent_event_id: "ev-messe" });
  });

  it("schickt null, wenn der Bezug gelöst wird", async () => {
    const parent = { id: "ev-messe", name: "Frühjahrsmesse", status: "scheduled" };
    serve({ ...LAN, parent_event_id: "ev-messe", parent_event: parent });
    renderPage("ev-lan");
    await screen.findByTestId("event-parent-option-ev-messe");
    expect(screen.getByTestId("event-parent-current")).toHaveTextContent("Gehört zu Frühjahrsmesse");
    fireEvent.click(within(screen.getByTestId("event-parent-option-none")).getByRole("radio"));
    fireEvent.click(screen.getByTestId("event-save"));
    await waitFor(() => expect(apiMock.patch).toHaveBeenCalledTimes(1));
    expect(apiMock.patch.mock.calls[0][1]).toEqual({ parent_event_id: null });
  });

  it("zeigt am Haupt-Event die Unter-Events statt der Wahl", async () => {
    serve({
      ...LAN, id: "ev-messe", name: "Frühjahrsmesse", visibility: "public",
      sub_events: [
        { id: "ev-lan", name: "Aussteller-LAN", status: "scheduled", visibility: "members" },
        { id: "ev-runde", name: "Vorstandsrunde", status: "draft", visibility: "internal" },
      ],
    });
    renderPage("ev-messe");
    const list = await screen.findByTestId("event-sub-events-admin");
    expect(list).toHaveTextContent("Dazu gehören 2 Events");
    expect(list).toHaveTextContent("Nur Vereinsmitglieder");
    expect(list).toHaveTextContent("Nur intern");
    expect(within(list).getByRole("link", { name: "Vorstandsrunde" })).toHaveAttribute("href", "/admin/events/ev-runde");
    expect(screen.queryByTestId("event-parent")).toBeNull();
    expect(apiMock.get.mock.calls.some(([url]) => url === "/events")).toBe(false);
  });

  // Review #2663: Die Leitung ohne Bereich Verein sieht interne Unter-Events nicht - nur ihre Zahl. Die Wahl bleibt gesperrt.
  it("nennt Unter-Events, die die Person nicht sehen darf, nur als Zahl und sperrt die Wahl", async () => {
    serve({
      ...LAN, id: "ev-messe", name: "Frühjahrsmesse", visibility: "public",
      sub_events: [{ id: "ev-lan", name: "Aussteller-LAN", status: "scheduled", visibility: "members" }],
      hidden_sub_events: 2,
    });
    renderPage("ev-messe");
    const list = await screen.findByTestId("event-sub-events-admin");
    // Oben nur die sichtbaren, darunter der Satz zu den verborgenen - sonst läse es sich wie drei plus zwei.
    expect(screen.getByTestId("event-sub-events-count")).toHaveTextContent("Dazu gehört 1 Event.");
    expect(screen.getByTestId("event-sub-events-hidden")).toHaveTextContent("Dazu gehören 2 weitere Events, die du nicht sehen darfst.");
    expect(list).not.toHaveTextContent("3 Events");
    expect(screen.queryByTestId("event-parent")).toBeNull();
  });

  it("sperrt die Wahl auch, wenn nur verborgene Unter-Events daran hängen", async () => {
    serve({ ...LAN, id: "ev-messe", name: "Frühjahrsmesse", visibility: "public", sub_events: [], hidden_sub_events: 1 });
    renderPage("ev-messe");
    expect(await screen.findByTestId("event-sub-events-hidden")).toHaveTextContent("Dazu gehört 1 weiteres Event, das du nicht sehen darfst.");
    expect(screen.queryByTestId("event-sub-events-count")).toBeNull();
    expect(screen.queryByTestId("event-parent")).toBeNull();
  });

  it("hängt das Event an einem verborgenen Haupt-Event, steht das da - ohne Wahl, Speichern lässt den Bezug", async () => {
    serve({ ...LAN, parent_event: null, parent_hidden: true });
    renderPage("ev-lan");
    expect(await screen.findByTestId("event-parent-hidden")).toHaveTextContent("Gehört zu einem Event, das du nicht sehen darfst.");
    expect(screen.queryByTestId("event-parent")).toBeNull();
    fireEvent.change(screen.getByTestId("event-name"), { target: { value: "Aussteller-LAN 2" } });
    fireEvent.click(screen.getByTestId("event-save"));
    await waitFor(() => expect(apiMock.patch).toHaveBeenCalledTimes(1));
    expect(apiMock.patch.mock.calls[0][1]).not.toHaveProperty("parent_event_id");
  });
});
