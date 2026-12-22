import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";

// „Discord verknüpfen“ (#2240): nur, wenn der Server `show` meldet - mit dem Weg zur Verknüpfung; Wegklicken merkt der
// Server für 30 Tage, die Karte ist dann weg.

const apiMock = { get: vi.fn(), post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock }));

const { DiscordLinkHint } = await import("./DiscordLinkHint");

function renderHint() {
  return render(<MemoryRouter><DiscordLinkHint /></MemoryRouter>);
}

beforeEach(() => {
  apiMock.get.mockReset();
  apiMock.post.mockReset();
});

test("fehlt, solange der Server nichts meldet oder Discord schon verknüpft ist", async () => {
  apiMock.get.mockResolvedValue({ data: { show: false } });
  renderHint();
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/me/discord-link-hint"));
  expect(screen.queryByTestId("discord-link-hint")).toBeNull();
});

test("bleibt weg, wenn die Abfrage scheitert", async () => {
  apiMock.get.mockRejectedValue(new Error("offline"));
  renderHint();
  await waitFor(() => expect(apiMock.get).toHaveBeenCalled());
  expect(screen.queryByTestId("discord-link-hint")).toBeNull();
});

test("zeigt Nutzen und den Weg zur Verknüpfung", async () => {
  apiMock.get.mockResolvedValue({ data: { show: true } });
  renderHint();
  const hint = await screen.findByTestId("discord-link-hint");
  expect(hint).toHaveTextContent("Discord verknüpfen");
  expect(hint).toHaveTextContent("Rang-Rolle");
  expect(hint).toHaveTextContent("Erfolge");
  expect(hint).toHaveTextContent("Anmeldung");
  expect(screen.getByTestId("discord-link-hint-link")).toHaveAttribute("href", "/einstellungen/profil?link=discord&tab=socials");
});

test("Wegklicken merkt der Server und nimmt die Karte weg", async () => {
  apiMock.get.mockResolvedValue({ data: { show: true } });
  apiMock.post.mockResolvedValue({ data: { show: false } });
  renderHint();
  await userEvent.click(await screen.findByTestId("discord-link-hint-close"));
  expect(screen.queryByTestId("discord-link-hint")).toBeNull();
  expect(apiMock.post).toHaveBeenCalledWith("/me/discord-link-hint/close");
});

test("eben verknüpft: einmal die Bestätigung, was jetzt im Discord passiert", async () => {
  apiMock.get.mockResolvedValue({ data: { show: false, confirm: true } });
  apiMock.post.mockResolvedValue({ data: { show: false } });
  renderHint();
  const confirm = await screen.findByTestId("discord-link-confirm");
  expect(confirm).toHaveTextContent("Discord ist verknüpft");
  expect(confirm).toHaveTextContent("Rang-Rolle");
  expect(screen.queryByTestId("discord-link-hint")).toBeNull();
  await userEvent.click(screen.getByTestId("discord-link-confirm-close"));
  expect(screen.queryByTestId("discord-link-confirm")).toBeNull();
  expect(apiMock.post).toHaveBeenCalledWith("/me/discord-link-hint/close");
});
