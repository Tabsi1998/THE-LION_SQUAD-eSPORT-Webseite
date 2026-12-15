import { act, fireEvent, render, screen } from "@testing-library/react";

// Gamertag-Mockup in der Kasse (#1710): anfordern beim Öffnen, nachfragen bis fertig, Bilder mit Breite und Alt-Text,
// gescheitert → noch einmal anfordern, und „bereit“ erst, wenn der Server es sagt. Erfundene Daten.

const apiMock = { get: vi.fn(), post: vi.fn() };
vi.mock("@/lib/api", () => ({
  api: apiMock,
  resolveMediaUrl: (url) => url,
  formatRequestError: (failure, fallback) => failure?.response?.data?.detail || fallback,
}));

const { default: CheckoutMockups, POLL_MS } = await import("./CheckoutMockups");

const image = { view: "front", view_label: "Vorne", width: 1000, height: 1000, alt: "Testshirt mit deinem Gamertag, Ansicht Vorne",
  src: "/api/shop/checkout/mockups/m1/front/960.webp", srcset: "/api/shop/checkout/mockups/m1/front/480.webp 480w" };

function answer(state, extra = {}) {
  const item = { position: 1, product_title: "Testshirt", variant_label: "Schwarz · M", state, detail: state === "done" ? null : "Die Vorschau wird noch erzeugt.", images: state === "done" ? [image] : [] };
  return { data: { items: [{ ...item, ...extra }], ready: state === "done", pending: state === "queued" || state === "submitted" } };
}

beforeEach(() => {
  vi.clearAllMocks();
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

test("fordert beim Öffnen an, fragt nach und meldet erst mit fertigem Bild „bereit“", async () => {
  apiMock.post.mockResolvedValue(answer("queued"));
  apiMock.get.mockResolvedValueOnce(answer("submitted")).mockResolvedValueOnce(answer("done"));
  const ready = vi.fn();
  render(<CheckoutMockups onReadyChange={ready} />);
  await act(async () => {});
  expect(apiMock.post).toHaveBeenCalledWith("/shop/checkout/mockups");
  expect(screen.getByTestId("checkout-mockup-1")).toHaveAttribute("data-state", "queued");
  expect(ready).toHaveBeenLastCalledWith(false);
  await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS); });
  expect(screen.getByTestId("checkout-mockup-1")).toHaveAttribute("data-state", "submitted");
  await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS); });
  expect(screen.getByTestId("checkout-mockup-1")).toHaveAttribute("data-state", "done");
  expect(ready).toHaveBeenLastCalledWith(true);
  const picture = screen.getByAltText(image.alt);
  expect(picture).toHaveAttribute("width", "240");
  expect(picture).toHaveAttribute("srcset", image.srcset);
  // Fertig: es wird nicht weiter gefragt.
  await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS * 3); });
  expect(apiMock.get).toHaveBeenCalledTimes(2);
  expect(screen.queryByTestId("checkout-mockups-again")).not.toBeInTheDocument();
});

test("gescheitert: zeigt den Satz des Servers und fordert auf Wunsch neu an", async () => {
  apiMock.post.mockResolvedValueOnce(answer("failed", { detail: "Für „Testshirt“ ließ sich keine Vorschau erzeugen." }))
    .mockResolvedValueOnce(answer("queued"));
  const ready = vi.fn();
  render(<CheckoutMockups onReadyChange={ready} />);
  await act(async () => {});
  expect(screen.getByTestId("checkout-mockup-1")).toHaveTextContent("ließ sich keine Vorschau erzeugen");
  expect(ready).toHaveBeenLastCalledWith(false);
  await act(async () => { fireEvent.click(screen.getByTestId("checkout-mockups-again")); });
  expect(apiMock.post).toHaveBeenCalledTimes(2);
  expect(screen.getByTestId("checkout-mockup-1")).toHaveAttribute("data-state", "queued");
});

test("zu viele Anfragen: die Meldung des Servers steht da", async () => {
  apiMock.post.mockRejectedValue({ response: { status: 429, data: { detail: "Zu viele Anfragen an den Shop." } } });
  render(<CheckoutMockups onReadyChange={vi.fn()} />);
  await act(async () => {});
  expect(screen.getByTestId("checkout-mockups-error")).toHaveTextContent("Zu viele Anfragen");
  expect(screen.getByTestId("checkout-mockups-again")).toBeInTheDocument();
});
