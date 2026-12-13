import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Vereins-T-Shirt beim Erstbeitritt (#2963): Schalter mit Grund, Liste mit Stand und Aktionen. Erfundene Daten.

const apiMock = { get: vi.fn(), post: vi.fn(), patch: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (err, fallback) => err?.response?.data?.detail || fallback }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const { ClubShirtList, ClubShirtSettings } = await import("./ShopClubShirts");

const LIST = {
  config: { enabled: false, product_id: "p1", enabled_at: null },
  sizes: ["M", "L"],
  status_labels: {},
  shirts: [
    { id: "s1", name: "Testperson Eins", status: "waiting_payment", status_label: "wartet auf die erste Beitragszahlung", size: "M", attention: "switch_off",
      attention_text: "Bezahlt, als die Automatik aus war - bei Bedarf von Hand bestellen.", invoice: { ref: "FA-1" } },
    { id: "s2", name: "Testperson Zwei", status: "ordered", status_label: "bestellt", size: "L", order_id: "o9" },
  ],
};

beforeEach(() => {
  vi.clearAllMocks();
  apiMock.get.mockImplementation(async (url) => ({ data: url === "/admin/shop/products" ? { products: [{ id: "p1", title: "Vereinsshirt" }] } : LIST }));
  apiMock.post.mockResolvedValue({ data: {} });
  apiMock.patch.mockResolvedValue({ data: {} });
});

test("Einschalten braucht einen Grund und geht an den Server", async () => {
  render(<ClubShirtSettings />);
  expect(await screen.findByTestId("club-shirt-settings-state")).toHaveTextContent("Automatik: aus");
  expect(screen.getByTestId("club-shirt-settings-state")).toHaveTextContent("Größen: M, L");
  fireEvent.click(screen.getByTestId("club-shirt-toggle-submit"));
  expect(screen.getByTestId("club-shirt-toggle-hint")).toBeInTheDocument();
  expect(apiMock.patch).not.toHaveBeenCalled();
  fireEvent.change(screen.getByTestId("club-shirt-toggle-reason"), { target: { value: "Printful-Konto steht" } });
  fireEvent.click(screen.getByTestId("club-shirt-toggle-submit"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/admin/shop/club-shirts/config", { enabled: true, reason: "Printful-Konto steht" }));
});

test("Liste: Hinweis, Link zur Bestellung und „Jetzt bestellen“ mit Grund", async () => {
  render(<MemoryRouter><ClubShirtList /></MemoryRouter>);
  expect(await screen.findByTestId("club-shirt-s1-attention")).toHaveTextContent("Automatik aus war");
  expect(screen.getByTestId("club-shirt-s2")).toHaveTextContent("Bestellung öffnen");
  expect(screen.queryByTestId("club-shirt-s2-order-form")).toBeNull();
  fireEvent.change(screen.getByTestId("club-shirt-s1-order-reason"), { target: { value: "nachträglich" } });
  fireEvent.click(screen.getByTestId("club-shirt-s1-order-submit"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/shop/club-shirts/s1/action", { action: "order", reason: "nachträglich" }));
});

test("ohne Einträge und mit Schalter aus bleibt die Liste weg; eine fremde Antwort stört nicht", async () => {
  apiMock.get.mockResolvedValue({ data: { ...LIST, shirts: [] } });
  const { container } = render(<MemoryRouter><ClubShirtList /></MemoryRouter>);
  await waitFor(() => expect(apiMock.get).toHaveBeenCalled());
  expect(container).toBeEmptyDOMElement();
  apiMock.get.mockResolvedValue({ data: { config: { stage: "off" } } });
  const other = render(<ClubShirtSettings />);
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledTimes(3));
  expect(other.container).toBeEmptyDOMElement();
});
