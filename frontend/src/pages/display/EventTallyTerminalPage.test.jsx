import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";

// Terminal der Getränke-Strichliste (#2616): Name antippen, Getränk wählen, fertig. Danach kurz die eigene Summe und
// „Rückgängig“, dann von selbst zurück zu den Namen. Ohne gültigen Zugang nur der Hinweis.

const apiMock = { get: vi.fn(), post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, resolveMediaUrl: (url) => url || "" }));

const { default: EventTallyTerminalPage } = await import("./EventTallyTerminalPage");

const VIEW = {
  event: { id: "e1", name: "Silvesterparty" }, status: "open",
  drinks: [{ id: "d1", name: "Bier", price_cents: 350 }, { id: "d2", name: "Cola", price_cents: 200 }],
  guests: [{ key: "user:u1", kind: "user", name: "Lena" }, { key: "user:u2", kind: "user", name: "Paula" }],
};

beforeEach(() => vi.clearAllMocks());
afterEach(() => vi.useRealTimers());

function show() {
  return render(
    <MemoryRouter initialEntries={["/display/event/e1/strichliste?key=geheim"]}>
      <Routes><Route path="/display/event/:id/strichliste" element={<EventTallyTerminalPage />} /></Routes>
    </MemoryRouter>,
  );
}

test("Namen als Kacheln, Getränk wählen, Bestätigung mit eigener Summe und zurück zu den Namen", async () => {
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url.includes("/guests/") ? { key: "user:u2", name: "Paula", last_mark: null } : VIEW }));
  apiMock.post.mockResolvedValue({ data: { mark: { id: "m1", drink_name: "Bier", price_cents: 350 }, guest: { key: "user:u2", name: "Paula" }, total_cents: 700 } });
  show();
  fireEvent.click(await screen.findByTestId("tally-terminal-guest-user:u2"));
  expect(apiMock.get).toHaveBeenCalledWith("/events/e1/tally/terminal", { params: { key: "geheim" } });
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/events/e1/tally/terminal/guests/user%3Au2", { params: { key: "geheim" } }));
  expect(screen.getByRole("heading", { name: "Für Paula" })).toBeInTheDocument();
  fireEvent.click(screen.getByTestId("tally-terminal-drink-d1"));
  expect(await screen.findByTestId("tally-terminal-confirm-text")).toHaveTextContent("Bier für Paula");
  expect(screen.getByTestId("tally-terminal-own-total")).toHaveTextContent("Deine Summe: 7,00 €");
  const [url, body, options] = apiMock.post.mock.calls[0];
  expect(url).toBe("/events/e1/tally/terminal/marks");
  expect(body).toMatchObject({ guest_key: "user:u2", drink_id: "d1" });
  expect(body.tap_id).toBeTruthy();
  expect(options).toEqual({ params: { key: "geheim" } });
  fireEvent.click(screen.getByTestId("tally-terminal-done"));
  expect(await screen.findByTestId("tally-terminal-guest-user:u1")).toBeInTheDocument();
});

test("nach der Bestätigung geht es von selbst zurück", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url.includes("/guests/") ? { last_mark: null } : VIEW }));
  apiMock.post.mockResolvedValue({ data: { mark: { id: "m1", drink_name: "Cola", price_cents: 200 }, guest: { name: "Lena" }, total_cents: 200 } });
  show();
  fireEvent.click(await screen.findByTestId("tally-terminal-guest-user:u1"));
  fireEvent.click(await screen.findByTestId("tally-terminal-drink-d2"));
  expect(await screen.findByTestId("tally-terminal-confirm")).toBeInTheDocument();
  await act(async () => { vi.advanceTimersByTime(5100); });
  expect(screen.queryByTestId("tally-terminal-confirm")).toBeNull();
  expect(screen.getByTestId("tally-terminal-guest-user:u1")).toBeInTheDocument();
});

test("Rückgängig nimmt den eben gesetzten Strich zurück; der letzte Strich dieses Terminals steht beim Namen", async () => {
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url.includes("/guests/")
    ? { key: "user:u1", name: "Lena", last_mark: { id: "m9", drink_name: "Bier", price_cents: 350, created_at: "2026-12-31T20:14:00Z" } } : VIEW }));
  apiMock.post.mockResolvedValue({ data: { ok: true, total_cents: 0 } });
  show();
  fireEvent.click(await screen.findByTestId("tally-terminal-guest-user:u1"));
  const undoLast = await screen.findByTestId("tally-terminal-undo-last");
  expect(undoLast).toHaveTextContent("Letzten Strich zurücknehmen: Bier · 21:14");
  fireEvent.click(undoLast);
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/events/e1/tally/terminal/marks/m9/revoke", {}, { params: { key: "geheim" } }));
  expect(await screen.findByTestId("tally-terminal-confirm-text")).toHaveTextContent("Bier zurückgenommen");
  // Nach dem Zurücknehmen keine Summe - sonst ließe sich jede Summe am Terminal auslesen (Review #2616-4).
  expect(screen.queryByTestId("tally-terminal-own-total")).toBeNull();
});

test("ohne gültigen Zugang nur der Hinweis", async () => {
  apiMock.get.mockRejectedValue({ response: { status: 403, data: { detail: "Dieser Terminal-Zugang gilt nicht (mehr)." } } });
  show();
  expect(await screen.findByTestId("tally-terminal-refused")).toHaveTextContent("gilt nicht");
  expect(screen.queryByTestId("tally-terminal-guest-user:u1")).toBeNull();
});

test("abgeschlossene Liste: keine Kacheln mehr", async () => {
  apiMock.get.mockResolvedValue({ data: { ...VIEW, status: "closed" } });
  show();
  expect(await screen.findByTestId("tally-terminal-closed")).toBeInTheDocument();
  expect(screen.queryByTestId("tally-terminal-guest-user:u1")).toBeNull();
});

test("ein Fehler beim Tippen steht in Warnfarbe", async () => {
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url.includes("/guests/") ? { last_mark: null } : VIEW }));
  apiMock.post.mockRejectedValue({ response: { status: 403, data: { detail: "Striche gibt es nur für Angemeldete dieses Events." } } });
  show();
  fireEvent.click(await screen.findByTestId("tally-terminal-guest-user:u1"));
  fireEvent.click(await screen.findByTestId("tally-terminal-drink-d1"));
  const message = await screen.findByTestId("tally-terminal-message");
  expect(message).toHaveTextContent("nur für Angemeldete");
  expect(message.className).toContain("text-warn");
});

test("Netzfehler, zurück zu den Namen, neuer Tipp: neue Kennung - ein echter zweiter Strich", async () => {
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url.includes("/guests/") ? { last_mark: null } : VIEW }));
  apiMock.post.mockRejectedValueOnce(new Error("offline"));
  apiMock.post.mockResolvedValueOnce({ data: { mark: { id: "m2", drink_name: "Bier", price_cents: 350 }, guest: { name: "Lena" }, total_cents: 350, duplicate: false } });
  show();
  fireEvent.click(await screen.findByTestId("tally-terminal-guest-user:u1"));
  fireEvent.click(await screen.findByTestId("tally-terminal-drink-d1"));
  expect(await screen.findByTestId("tally-terminal-message")).toHaveTextContent("Keine Verbindung");
  fireEvent.click(screen.getByTestId("tally-terminal-back"));
  fireEvent.click(await screen.findByTestId("tally-terminal-guest-user:u1"));
  fireEvent.click(await screen.findByTestId("tally-terminal-drink-d1"));
  expect(await screen.findByTestId("tally-terminal-confirm-detail")).toHaveTextContent("3,50 € eingetragen");
  expect(apiMock.post.mock.calls[1][1].tap_id).not.toBe(apiMock.post.mock.calls[0][1].tap_id);
});

test("war der Tipp schon angekommen, sagt das Terminal das - kein „eingetragen“", async () => {
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url.includes("/guests/") ? { last_mark: null } : VIEW }));
  apiMock.post.mockResolvedValue({ data: { mark: { id: "m1", drink_name: "Bier", price_cents: 350 }, guest: { name: "Lena" }, total_cents: 350, duplicate: true } });
  show();
  fireEvent.click(await screen.findByTestId("tally-terminal-guest-user:u1"));
  fireEvent.click(await screen.findByTestId("tally-terminal-drink-d1"));
  expect(await screen.findByTestId("tally-terminal-confirm-detail")).toHaveTextContent("War schon eingetragen");
});

test("außerhalb des Zeitfensters ein freundlicher Satz statt der Namen; gleiche Namen mit Zusatz", async () => {
  apiMock.get.mockResolvedValue({ data: { ...VIEW, window: "before", window_text: "Die Strichliste öffnet Do 31. Dezember · 17:00 – zwei Stunden vor Beginn.", guests: [], drinks: [] } });
  const { unmount } = show();
  expect(await screen.findByTestId("tally-terminal-window")).toHaveTextContent("öffnet Do 31. Dezember");
  unmount();
  apiMock.get.mockResolvedValue({ data: { ...VIEW, guests: [{ key: "r:a", kind: "user", name: "Anna", tag: "B." }, { key: "r:b", kind: "door", name: "Anna", tag: "an der Tür" }] } });
  show();
  expect(await screen.findByTestId("tally-terminal-tag-r:a")).toHaveTextContent("B.");
  expect(screen.getByTestId("tally-terminal-tag-r:b")).toHaveTextContent("an der Tür");
});

test("eine Begleitung hat ihre eigene Kachel mit „Begleitung von …“ und bekommt den Strich unter ihrer Kennung", async () => {
  const guests = [...VIEW.guests, { key: "c:c1", kind: "companion", name: "Gast Anna", tag: "Begleitung von Paula" }];
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url.includes("/guests/") ? { key: "c:c1", name: "Gast Anna", last_mark: null } : { ...VIEW, guests } }));
  apiMock.post.mockResolvedValue({ data: { mark: { id: "m1", drink_name: "Cola", price_cents: 200 }, guest: { key: "c:c1", name: "Gast Anna" }, total_cents: 200 } });
  show();
  expect(await screen.findByTestId("tally-terminal-tag-c:c1")).toHaveTextContent("Begleitung von Paula");
  fireEvent.click(screen.getByTestId("tally-terminal-guest-c:c1"));
  fireEvent.click(await screen.findByTestId("tally-terminal-drink-d2"));
  expect(await screen.findByTestId("tally-terminal-confirm-text")).toHaveTextContent("Cola für Gast Anna");
  expect(apiMock.post.mock.calls[0][1]).toMatchObject({ guest_key: "c:c1", drink_id: "d2" });
});

test("Getränke als große Kacheln mit ihrem Bild der Website; ohne Bild das Glas-Symbol, nie eine leere Fläche (#2634)", async () => {
  const drinks = [{ id: "d1", name: "Bier", price_cents: 350, image_url: "/api/static/uploads/bier.png" }, { id: "d2", name: "Cola", price_cents: 200, image_url: null }];
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url.includes("/guests/") ? { last_mark: null } : { ...VIEW, drinks } }));
  apiMock.post.mockResolvedValue({ data: { mark: { id: "m1", drink_id: "d1", drink_name: "Bier", price_cents: 350 }, guest: { name: "Lena" }, total_cents: 350 } });
  show();
  fireEvent.click(await screen.findByTestId("tally-terminal-guest-user:u1"));
  const withImage = await screen.findByTestId("tally-terminal-drink-image-d1");
  expect(withImage).toHaveAttribute("data-image", "bild");
  const img = withImage.querySelector("img");
  expect(img.getAttribute("src")).toContain("/api/static/uploads/bier.png");
  expect(img.getAttribute("srcset")).toContain("bier.png?w=160");
  expect(img.getAttribute("alt")).toBe("");
  expect(screen.getByTestId("tally-terminal-drink-image-d2")).toHaveAttribute("data-image", "platzhalter");
  expect(screen.getByTestId("tally-terminal-drink-image-d2").querySelector("svg")).not.toBeNull();
  // Lädt ein Bild nicht, steht der Platzhalter da.
  fireEvent.error(img);
  expect(screen.getByTestId("tally-terminal-drink-image-d1")).toHaveAttribute("data-image", "platzhalter");
  fireEvent.click(screen.getByTestId("tally-terminal-drink-d1"));
  expect(await screen.findByTestId("tally-terminal-confirm-image")).toBeInTheDocument();
});

test("Bestand (#2655): ab 5 „Nur noch X“, bei 0 der Stempel „Ausverkauft“ und die Kachel ist nicht tippbar; ohne Bestand nichts davon", async () => {
  const drinks = [
    { id: "d1", name: "Bier", price_cents: 350, sold_out: false, stock_left: 3 },
    { id: "d2", name: "Cola", price_cents: 200, sold_out: true, stock_left: 0 },
    { id: "d3", name: "Spritzer", price_cents: 250, sold_out: false, stock_left: null },
    { id: "d4", name: "Wasser", price_cents: 0 },
  ];
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url.includes("/guests/") ? { last_mark: null } : { ...VIEW, drinks } }));
  show();
  fireEvent.click(await screen.findByTestId("tally-terminal-guest-user:u1"));
  expect(await screen.findByTestId("tally-terminal-drink-left-d1")).toHaveTextContent("Nur noch 3");
  const stamp = screen.getByTestId("tally-terminal-drink-stamp-d2");
  expect(stamp).toHaveTextContent("Ausverkauft");
  const soldOut = screen.getByTestId("tally-terminal-drink-d2");
  expect(soldOut).toBeDisabled();
  expect(soldOut).toHaveAttribute("data-sold-out", "true");
  expect(soldOut).toHaveAccessibleName(/Cola.*ausverkauft/i);
  fireEvent.click(soldOut);
  expect(apiMock.post).not.toHaveBeenCalled();
  expect(screen.queryByTestId("tally-terminal-drink-left-d3")).toBeNull();
  expect(screen.queryByTestId("tally-terminal-drink-left-d4")).toBeNull();
  expect(screen.queryByTestId("tally-terminal-drink-stamp-d4")).toBeNull();
  expect(screen.getByTestId("tally-terminal-drink-d4")).not.toBeDisabled();
});

const CASH = { key: "user:u2", name: "Paula", balance_cents: 550, overpaid_cents: 0, last_payment: null };
const auth = { params: { key: "geheim" } };
function answer(cash = CASH) {
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url.endsWith("/cash") ? cash : url.includes("/guests/") ? { key: "user:u2", name: "Paula", last_mark: null } : VIEW }));
}

test("Geld einwerfen: erst dann steht da, was offen ist; passend oder mehr, danach zurücknehmen", async () => {
  answer();
  apiMock.post.mockResolvedValueOnce({ data: { payment: { id: "p1", cents: 2000 }, guest: { name: "Paula" }, balance_cents: 0, overpaid_cents: 1450 } }).mockResolvedValueOnce({ data: { ok: true } });
  show();
  fireEvent.click(await screen.findByTestId("tally-terminal-guest-user:u2"));
  expect(screen.queryByText(/Offen:/)).toBeNull();
  fireEvent.click(await screen.findByTestId("tally-terminal-cash-open"));
  expect(await screen.findByTestId("tally-terminal-cash-state")).toHaveTextContent("Offen: 5,50 €");
  expect(screen.getByTestId("tally-terminal-pay-exact")).toHaveTextContent("5,50 €");
  fireEvent.click(screen.getByTestId("tally-terminal-pay-2000"));
  expect(await screen.findByTestId("tally-terminal-confirm-text")).toHaveTextContent("20,00 € von Paula");
  expect(screen.getByTestId("tally-terminal-balance")).toHaveTextContent("Guthaben: 14,50 €");
  expect(apiMock.post).toHaveBeenCalledWith("/events/e1/tally/terminal/payments", { guest_key: "user:u2", cents: 2000, tap_id: expect.any(String) }, auth);
  fireEvent.click(screen.getByTestId("tally-terminal-undo"));
  await waitFor(() => expect(apiMock.post).toHaveBeenLastCalledWith("/events/e1/tally/terminal/payments/p1/revoke", { guest_key: "user:u2" }, auth));
  expect(await screen.findByTestId("tally-terminal-confirm-detail")).toHaveTextContent("nimm das Geld wieder heraus");
});

test("eigener Betrag; bei einer Störung trägt der zweite Versuch dieselbe Kennung", async () => {
  answer({ ...CASH, balance_cents: 0 });
  apiMock.post.mockRejectedValueOnce({ response: { status: 502, data: {} } }).mockResolvedValueOnce({ data: { payment: { id: "p1", cents: 750 }, balance_cents: 0, overpaid_cents: 750 } });
  show();
  fireEvent.click(await screen.findByTestId("tally-terminal-guest-user:u2"));
  fireEvent.click(await screen.findByTestId("tally-terminal-cash-open"));
  expect(await screen.findByTestId("tally-terminal-cash-state")).toHaveTextContent("Alles bezahlt");
  expect(screen.queryByTestId("tally-terminal-pay-exact")).toBeNull();
  expect(screen.getByTestId("tally-terminal-pay-own-pay")).toBeDisabled();
  fireEvent.change(screen.getByTestId("tally-terminal-pay-own"), { target: { value: "7,50" } });
  fireEvent.click(screen.getByTestId("tally-terminal-pay-own-pay"));
  expect(await screen.findByTestId("tally-terminal-message")).toHaveTextContent("noch einmal");
  fireEvent.click(screen.getByTestId("tally-terminal-pay-own-pay"));
  await screen.findByTestId("tally-terminal-confirm");
  expect(apiMock.post.mock.calls[1][1]).toEqual(apiMock.post.mock.calls[0][1]);
});

test("nach dem Getränk gleich zahlen; wer weggeht, lässt keine Summe stehen", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  answer();
  apiMock.post.mockResolvedValue({ data: { mark: { id: "m1", drink_name: "Bier", price_cents: 350 }, guest: { name: "Paula" }, total_cents: 550, balance_cents: 550, overpaid_cents: 0 } });
  show();
  fireEvent.click(await screen.findByTestId("tally-terminal-guest-user:u2"));
  fireEvent.click(screen.getByTestId("tally-terminal-drink-d1"));
  fireEvent.click(await screen.findByTestId("tally-terminal-pay-now"));
  expect(await screen.findByTestId("tally-terminal-cash")).toBeInTheDocument();
  await act(async () => { vi.advanceTimersByTime(6000); });
  expect(screen.getByTestId("tally-terminal-cash")).toBeInTheDocument();
  await act(async () => { vi.advanceTimersByTime(55000); });
  expect(screen.queryByTestId("tally-terminal-cash")).toBeNull();
  expect(screen.getByTestId("tally-terminal-guest-user:u1")).toBeInTheDocument();
});
