import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Getränke-Strichliste auf der Event-Seite (#2616): Getränke für alle, Striche und Summe nur für die Person selbst,
// Zurücknehmen der eigenen Striche, Gründe für alle, die nicht dürfen. Fehler in Warnfarbe.

const apiMock = { get: vi.fn(), post: vi.fn() };
const toastMock = { success: vi.fn(), error: vi.fn(), info: vi.fn() };
const confirmMock = vi.fn(() => Promise.resolve(true));
vi.mock("@/lib/api", () => ({ api: apiMock, resolveMediaUrl: (url) => url || "" }));
vi.mock("sonner", () => ({ toast: toastMock }));
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => confirmMock }));

const { EventTally } = await import("./EventTally");

const NOW = new Date("2026-12-31T21:00:00Z");
const DRINKS = [{ id: "d1", name: "Bier", price_cents: 350 }, { id: "d2", name: "Cola", price_cents: 200 }];
const OWN = { key: "user:u1", self: true, count: 1, total_cents: 350, paid_cents: 0, balance_cents: 350, pay_status: "open",
  marks: [{ id: "m1", drink_name: "Bier", price_cents: 350, created_at: "2026-12-31T20:30:00Z", via_label: "Terminal", can_revoke: true }] };
const TALLY = { enabled: true, status: "open", drinks: DRINKS, can_mark: true, reason: null, reason_text: "", guests: [OWN] };

beforeEach(() => vi.clearAllMocks());

function show(tally) {
  return render(<MemoryRouter><EventTally event={{ id: "e1", tally }} now={NOW} /></MemoryRouter>);
}

test("ohne Strichliste bleibt die Seite still", () => {
  show(undefined);
  expect(screen.queryByTestId("event-tally")).toBeNull();
  show({ enabled: false });
  expect(screen.queryByTestId("event-tally")).toBeNull();
});

test("eigene Summe, Getränke mit Preis, eigene Striche mit Zeit und Weg", () => {
  show(TALLY);
  expect(screen.getByTestId("event-tally-total")).toHaveTextContent("3,50 €");
  expect(screen.getByTestId("event-tally-sumline")).toHaveTextContent("1 Strich · 3,50 €");
  expect(screen.getByTestId("event-tally-pay")).toHaveTextContent("Offen");
  expect(screen.getByTestId("event-tally-drink-d1")).toHaveTextContent("Bier3,50 €");
  expect(screen.getByTestId("event-tally-marks")).toHaveTextContent("Bier · 3,50 €");
  expect(screen.getByTestId("event-tally-marks")).toHaveTextContent("heute 21:30 · Terminal");
});

test("Tippen setzt einen Strich mit Kennung - ein zweiter Tipp während der Anfrage zählt nicht", async () => {
  let resolve;
  apiMock.post.mockReturnValue(new Promise((done) => { resolve = done; }));
  show(TALLY);
  fireEvent.click(screen.getByTestId("event-tally-drink-d2"));
  fireEvent.click(screen.getByTestId("event-tally-drink-d2"));
  expect(apiMock.post).toHaveBeenCalledTimes(1);
  const [url, body] = apiMock.post.mock.calls[0];
  expect(url).toBe("/events/e1/tally/marks");
  expect(body.drink_id).toBe("d2");
  expect(body.tap_id).toMatch(/^[A-Za-z0-9_-]{8,64}$/);
  resolve({ data: { tally: { ...TALLY, guests: [{ ...OWN, count: 2, total_cents: 550 }] } } });
  await waitFor(() => expect(screen.getByTestId("event-tally-total")).toHaveTextContent("5,50 €"));
  expect(toastMock.success).toHaveBeenCalledWith("Cola eingetragen.");
});

test("ohne Verbindung bleibt die Kennung - der nächste Tipp ist derselbe", async () => {
  apiMock.post.mockRejectedValueOnce(new Error("offline"));
  show(TALLY);
  fireEvent.click(screen.getByTestId("event-tally-drink-d1"));
  const message = await screen.findByTestId("event-tally-message");
  expect(message).toHaveTextContent("Keine Verbindung");
  expect(message.className).toContain("text-warn");
  expect(message.className).not.toContain("text-live");
  apiMock.post.mockResolvedValueOnce({ data: { tally: TALLY } });
  fireEvent.click(screen.getByTestId("event-tally-drink-d1"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledTimes(2));
  expect(apiMock.post.mock.calls[1][1].tap_id).toBe(apiMock.post.mock.calls[0][1].tap_id);
});

test("eigenen Strich zurücknehmen", async () => {
  apiMock.post.mockResolvedValue({ data: { tally: { ...TALLY, guests: [{ ...OWN, count: 0, total_cents: 0, marks: [] }] } } });
  show(TALLY);
  fireEvent.click(screen.getByTestId("event-tally-revoke-m1"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/events/e1/tally/marks/m1/revoke", {}, undefined));
  expect(confirmMock).toHaveBeenCalled();
  await waitFor(() => expect(screen.getByTestId("event-tally-total")).toHaveTextContent("0,00 €"));
});

test("wer nicht darf, sieht Getränke und den Grund - keine Knöpfe, keine Summe", () => {
  show({ ...TALLY, can_mark: false, reason: "waitlist", reason_text: "Du stehst auf der Warteliste.", guests: [] });
  expect(screen.getByTestId("event-tally-reason")).toHaveTextContent("Warteliste");
  expect(screen.queryByTestId("event-tally-own")).toBeNull();
  expect(screen.getByTestId("event-tally-drink-d1").tagName).not.toBe("BUTTON");
});

test("abgeschlossen: Hinweis, kein Zurücknehmen", () => {
  show({ ...TALLY, status: "closed", can_mark: false, guests: [{ ...OWN, marks: [{ ...OWN.marks[0], can_revoke: false }] }] });
  expect(screen.getByTestId("event-tally-status")).toHaveTextContent("Abgeschlossen");
  expect(screen.getByTestId("event-tally-closed")).toBeInTheDocument();
  expect(screen.queryByTestId("event-tally-revoke-m1")).toBeNull();
});

test("nach einer Minute ohne Antwort ist ein neuer Tipp ein neuer Strich", async () => {
  const clock = vi.spyOn(Date, "now").mockReturnValue(1_000_000);
  apiMock.post.mockRejectedValueOnce(new Error("offline"));
  apiMock.post.mockResolvedValueOnce({ data: { tally: TALLY, duplicate: false } });
  show(TALLY);
  fireEvent.click(screen.getByTestId("event-tally-drink-d1"));
  await screen.findByTestId("event-tally-message");
  clock.mockReturnValue(1_000_000 + 61_000);
  fireEvent.click(screen.getByTestId("event-tally-drink-d1"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledTimes(2));
  expect(apiMock.post.mock.calls[1][1].tap_id).not.toBe(apiMock.post.mock.calls[0][1].tap_id);
  clock.mockRestore();
});

test("war der Tipp schon angekommen, steht „war schon eingetragen“ statt „eingetragen“", async () => {
  apiMock.post.mockResolvedValue({ data: { tally: TALLY, duplicate: true } });
  show(TALLY);
  fireEvent.click(screen.getByTestId("event-tally-drink-d1"));
  await waitFor(() => expect(toastMock.info).toHaveBeenCalledWith("Bier war schon eingetragen."));
  expect(toastMock.success).not.toHaveBeenCalled();
});

test("Striche vom Terminal und von der Verwaltung lassen sich am Handy nicht zurücknehmen", () => {
  show({ ...TALLY, guests: [{ ...OWN, marks: [{ ...OWN.marks[0], can_revoke: false }] }] });
  expect(screen.queryByTestId("event-tally-revoke-m1")).toBeNull();
  expect(screen.getByTestId("event-tally-revoke-hint")).toHaveTextContent("korrigiert die Verwaltung");
});

test("außerhalb des Zeitfensters der Satz dazu", () => {
  show({ ...TALLY, can_mark: false, window: "before", window_text: "Die Strichliste öffnet Do 31. Dezember · 17:00 – zwei Stunden vor Beginn." });
  expect(screen.getByTestId("event-tally-window")).toHaveTextContent("öffnet");
});test("jedes Getränk zeigt sein Bild, ohne Bild das Glas-Symbol; die eigenen Striche klein mit dem Bild des Getränks (#2634)", () => {
  const drinks = [{ ...DRINKS[0], image_url: "/api/static/uploads/bier.png" }, { ...DRINKS[1], image_url: null }];
  const own = { ...OWN, marks: [{ ...OWN.marks[0], drink_id: "d1", drink_image_url: "/api/static/uploads/bier.png" }] };
  show({ ...TALLY, drinks, guests: [own] });
  const image = screen.getByTestId("event-tally-drink-image-d1");
  expect(image).toHaveAttribute("data-image", "bild");
  expect(image.querySelector("img").getAttribute("sizes")).toBe("48px");
  expect(screen.getByTestId("event-tally-drink-image-d2")).toHaveAttribute("data-image", "platzhalter");
  expect(screen.getByTestId("event-tally-marks").querySelector('[data-image="bild"]')).not.toBeNull();
  // Auch ohne Strichrecht (nur ansehen) stehen die Bilder da.
  show({ ...TALLY, drinks, can_mark: false, guests: [] });
  expect(screen.getAllByTestId("event-tally-drink-image-d1")).toHaveLength(2);
});

test("Bestand (#2655): ausverkauft mit Stempel und nicht tippbar, ab 5 „Nur noch X“", () => {
  const drinks = [{ id: "d1", name: "Bier", price_cents: 350, sold_out: true, stock_left: 0 }, { id: "d2", name: "Cola", price_cents: 200, sold_out: false, stock_left: 4 }];
  show({ ...TALLY, drinks });
  expect(screen.getByTestId("event-tally-drink-stamp-d1")).toHaveTextContent("Ausverkauft");
  expect(screen.getByTestId("event-tally-drink-d1")).toBeDisabled();
  fireEvent.click(screen.getByTestId("event-tally-drink-d1"));
  expect(apiMock.post).not.toHaveBeenCalled();
  expect(screen.getByTestId("event-tally-drink-left-d2")).toHaveTextContent("Nur noch 4");
  expect(screen.getByTestId("event-tally-drink-d2")).not.toBeDisabled();
});

test("Bestand (#2655): die Event-Seite lädt im Takt nach, solange sie sichtbar und die Liste offen ist", async () => {
  vi.useFakeTimers({ toFake: ["setInterval", "clearInterval", "Date"] });
  let visibility = "visible";
  vi.spyOn(document, "visibilityState", "get").mockImplementation(() => visibility);
  try {
    apiMock.get.mockResolvedValue({ data: { ...TALLY, drinks: [{ ...DRINKS[0], sold_out: true, stock_left: 0 }, DRINKS[1]] } });
    const { unmount } = show(TALLY);
    expect(screen.getByTestId("event-tally-drink-d1")).toBeEnabled();
    await act(async () => { vi.advanceTimersByTime(30000); });
    expect(apiMock.get).toHaveBeenCalledWith("/events/e1/tally", undefined);
    await waitFor(() => expect(screen.getByTestId("event-tally-drink-d1")).toBeDisabled());
    expect(screen.getByTestId("event-tally-drink-stamp-d1")).toBeInTheDocument();
    visibility = "hidden";
    await act(async () => { document.dispatchEvent(new Event("visibilitychange")); vi.advanceTimersByTime(120000); });
    expect(apiMock.get).toHaveBeenCalledTimes(1);
    unmount();
    // Abgeschlossen oder vorbei: kein Nachladen mehr.
    visibility = "visible";
    apiMock.get.mockClear();
    show({ ...TALLY, status: "closed", can_mark: false });
    show({ ...TALLY, window: "after", can_mark: false });
    await act(async () => { vi.advanceTimersByTime(120000); });
    expect(apiMock.get).not.toHaveBeenCalled();
  } finally {
    vi.useRealTimers();
    vi.restoreAllMocks();
  }
});
test("Geld eingeworfen: passend eintragen, die eigene Zahlung steht da und lässt sich zurücknehmen", async () => {
  const paid = { ...TALLY, guests: [{ ...OWN, paid_cents: 350, balance_cents: 0, pay_status: "paid",
    payments: [{ id: "p2", cents: 350, payout: false, paid_at: "2026-12-31T20:50:00Z", via_label: "Handy/Website", can_revoke: true },
      { id: "p1", cents: 500, payout: false, paid_at: "2026-12-31T20:40:00Z", via_label: "Terminal", can_revoke: false }] }] };
  apiMock.post.mockResolvedValueOnce({ data: { tally: paid } }).mockResolvedValueOnce({ data: { tally: TALLY } });
  show(TALLY);
  fireEvent.click(screen.getByTestId("event-tally-pay-in-exact"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/events/e1/tally/payments", { cents: 350, tap_id: expect.any(String) }, undefined));
  expect(await screen.findByTestId("event-tally-payments")).toHaveTextContent("3,50 € bezahltheute 21:50 · Handy/Website");
  expect(screen.getByTestId("event-tally-pay")).toHaveTextContent("Bezahlt");
  expect(screen.queryByTestId("event-tally-payment-revoke-p1")).toBeNull();
  fireEvent.click(screen.getByTestId("event-tally-payment-revoke-p2"));
  await waitFor(() => expect(apiMock.post).toHaveBeenLastCalledWith("/events/e1/tally/payments/p2/revoke", {}, undefined));
  expect(await screen.findByTestId("event-tally-pay")).toHaveTextContent("Offen");
});

test("wer nicht buchen darf, sieht auch kein Einzahlen", () => {
  show({ ...TALLY, can_mark: false, status: "closed" });
  expect(screen.queryByTestId("event-tally-cash")).toBeNull();
});
