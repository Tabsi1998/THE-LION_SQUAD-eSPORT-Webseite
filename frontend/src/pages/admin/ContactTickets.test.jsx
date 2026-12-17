import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

// Tickets im Discord (#2252): der Kasten in der Inbox zeigt Stand, Grund und Knöpfe passend zum Stand - der Link nur zu
// discord.com; die Einstellungen speichern nur Themen mit Server.

const apiMock = { get: vi.fn(), post: vi.fn(), put: vi.fn() };
const toastMock = { success: vi.fn(), error: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatApiError: (detail) => detail || "Fehler" }));
vi.mock("sonner", () => ({ toast: toastMock }));

const { TicketBox, TicketSettings } = await import("./ContactTickets");

const OPEN = { id: "t1", state: "open", mode: "channel", url: "https://discord.com/channels/1/2", claimed_by_name: "Vera" };

beforeEach(() => vi.clearAllMocks());

test("offen: Link in den Discord und Schließen; nach dem Klick kommt der neue Stand zurück", async () => {
  const onChange = vi.fn();
  apiMock.post.mockResolvedValue({ data: { ...OPEN, state: "closed" } });
  render(<TicketBox message={{ id: "c1", ticket: OPEN }} onChange={onChange} />);
  expect(screen.getByTestId("contact-ticket-state")).toHaveTextContent("Privater Kanal · offen · übernommen von Vera");
  expect(screen.getByTestId("contact-ticket-link")).toHaveAttribute("href", OPEN.url);
  expect(screen.queryByTestId("contact-ticket-reopen")).toBeNull();
  await userEvent.click(screen.getByTestId("contact-ticket-close"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/tickets/contact/c1/close"));
  expect(onChange).toHaveBeenCalledWith({ ...OPEN, state: "closed" }, "closed");
});

test("gescheitert: der Grund steht da, „Noch einmal öffnen“ - und eine fremde Adresse wird kein Link", () => {
  render(<TicketBox message={{ id: "c1", ticket: { id: "t1", state: "failed", mode: "thread", url: "https://example.test/x", error: "Dem Bot fehlen Rechte" } }} />);
  expect(screen.getByTestId("contact-ticket-error")).toHaveTextContent("Dem Bot fehlen Rechte");
  expect(screen.getByTestId("contact-ticket-retry")).toBeInTheDocument();
  expect(screen.queryByTestId("contact-ticket-link")).toBeNull();
});

test("ohne Ticket kein Kasten", () => {
  const { container } = render(<TicketBox message={{ id: "c1", ticket: null }} />);
  expect(container).toBeEmptyDOMElement();
});

test("Einstellungen: nur Themen mit Server gehen mit", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/tickets/settings") {
      return { data: { settings: { enabled: false, delete_after_days: 30, routes: {} }, topics: [{ value: "general", label: "Allgemeine Anfrage" }, { value: "press", label: "Presse" }],
        guilds: [{ guild_id: "11", name: "Hauptserver" }] } };
    }
    return { data: { ok: true, categories: [{ id: "21", name: "Tickets" }], channels: [], roles: [{ id: "31", name: "Vorstand" }] } };
  });
  apiMock.put.mockImplementation(async (_url, body) => ({ data: body }));
  const user = userEvent.setup();
  const { container } = render(<TicketSettings />);
  const details = container.querySelector("details");
  details.open = true;
  details.dispatchEvent(new Event("toggle"));
  await user.click(await screen.findByTestId("ticket-settings-enabled"));
  await user.selectOptions(screen.getByTestId("ticket-route-general-guild"), "11");
  const row = screen.getByTestId("ticket-route-general");
  await waitFor(() => expect(row.querySelectorAll("select")[2].querySelectorAll("option")).toHaveLength(2));
  await user.selectOptions(row.querySelectorAll("select")[2], "21");
  await user.selectOptions(row.querySelectorAll("select")[3], "31");
  await user.click(screen.getByTestId("ticket-settings-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/tickets/settings", {
    enabled: true, delete_after_days: 30, routes: { general: { guild_id: "11", parent_id: "21", role_id: "31", mode: "channel" } },
  }));
});
