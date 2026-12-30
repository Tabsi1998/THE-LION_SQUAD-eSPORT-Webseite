import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Meine Anfragen (#2252): Stand, Verlauf und der Weg ins Ticket im Discord. „Noch keine Anfragen“ nur nach einer
// erfolgreichen, leeren Antwort. Erfundene Daten.

const apiMock = { get: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock }));

const { default: MyRequestsPage, roomText } = await import("./MyRequestsPage");

const OPEN = {
  id: "c-1", topic: "support", topic_label: "Support", subject: "Anmeldung klappt nicht", message: "Hallo Team", status: "answered",
  created_at: "2026-12-20T10:00:00Z",
  replies: [{ text: "Schau bitte nach", at: "2026-12-20T11:00:00Z", team: true, author: "Team Support" }, { text: "Danke!", at: "2026-12-20T12:00:00Z", team: false, author: "Du" }],
  ticket: { id: "t-1", state: "open", url: "https://discord.com/channels/1/2", claimed_by_name: "Alex", deleted_at: null },
};
const CLOSED = { id: "c-2", topic: "verein", topic_label: "Verein und Mitgliedschaft", subject: "", message: "Frage", status: "closed", created_at: "2026-12-01T10:00:00Z", replies: [], ticket: null };

function renderPage() {
  return render(<MemoryRouter><MyRequestsPage /></MemoryRouter>);
}

beforeEach(() => {
  apiMock.get.mockReset();
});

test("zeigt Stand, Verlauf und den Weg ins offene Ticket", async () => {
  apiMock.get.mockResolvedValue({ data: { items: [OPEN, CLOSED] } });
  renderPage();
  expect(await screen.findByTestId("my-request-c-1")).toHaveTextContent("Anmeldung klappt nicht");
  expect(apiMock.get).toHaveBeenCalledWith("/tickets/mine", expect.anything());
  expect(screen.getByTestId("my-request-status-c-1")).toHaveTextContent("Beantwortet");
  expect(screen.getByTestId("my-request-status-c-2")).toHaveTextContent("Geschlossen");
  expect(screen.getByTestId("my-request-reply-c-1-0")).toHaveTextContent("Team Support");
  expect(screen.getByTestId("my-request-reply-c-1-1")).toHaveTextContent("Du");
  expect(screen.getByRole("link", { name: /Im Discord öffnen/ })).toHaveAttribute("href", "https://discord.com/channels/1/2");
  expect(screen.queryByTestId("my-request-room-c-2")).toBeNull();
});

test("ein geschlossenes Ticket zeigt seinen Stand, aber keinen Knopf in den Discord", async () => {
  const closedRoom = { ...CLOSED, ticket: { id: "t-2", state: "closed", url: "https://discord.com/channels/1/3", claimed_by_name: "", deleted_at: null } };
  apiMock.get.mockResolvedValue({ data: { items: [closedRoom] } });
  renderPage();
  expect(await screen.findByTestId("my-request-room-c-2")).toHaveTextContent("geschlossen");
  expect(screen.queryByRole("link", { name: /Im Discord öffnen/ })).toBeNull();
});

test("leer heißt „Noch keine Anfragen“", async () => {
  apiMock.get.mockResolvedValue({ data: { items: [] } });
  renderPage();
  expect(await screen.findByTestId("my-requests-empty")).toHaveTextContent("Noch keine Anfragen");
});

test("ein Ladefehler ist keine leere Liste", async () => {
  apiMock.get.mockRejectedValue(Object.assign(new Error("boom"), { response: { status: 500, data: {} } }));
  renderPage();
  expect(await screen.findByTestId("public-error-state")).toHaveTextContent("Anfragen konnten nicht geladen werden");
  expect(screen.queryByTestId("my-requests-empty")).toBeNull();
});

test("roomText: offen, übernommen, geschlossen, gelöscht", () => {
  expect(roomText(null)).toBeNull();
  expect(roomText({ state: "open" })).toBe("Ticket im Discord");
  expect(roomText({ state: "open", claimed_by_name: "Alex" })).toContain("übernommen von Alex");
  expect(roomText({ state: "closed" })).toContain("Direktnachricht");
  expect(roomText({ state: "closed", deleted_at: "2026-12-01" })).toBeNull();
  expect(roomText({ state: "failed" })).toBeNull();
});
