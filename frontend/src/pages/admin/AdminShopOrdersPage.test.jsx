import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";

// Bestellübersicht des Shops (#1723): Liste ohne Anschriften, Schnellfilter, Einzelansicht mit Aktionen und Notiz.
// Erfundene Daten.

const apiMock = { get: vi.fn(), post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (err, fallback) => err?.response?.data?.detail || fallback, resolveMediaUrl: (url) => url }));
vi.mock("@/components/tls/AdminLayout", () => ({ AdminLayout: ({ children }) => <div>{children}</div> }));
vi.mock("./ShopTabs", () => ({ default: () => null }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const { default: AdminShopOrdersPage } = await import("./AdminShopOrdersPage");

const LIST = {
  orders: [
    { id: "o1", number: "LSW-AAAA000001", status: "failed", status_label: "Fehler", created_at: "2026-12-01T10:00:00Z", buyer_kind: "member", source: "buyer", total_cents: 2590, currency: "EUR", invoice_ref: "RE-1", attention: { reason: "Angehalten", held: true } },
    { id: "o2", number: "LSW-AAAA000002", status: "awaiting_release", status_label: "wartet auf Freigabe", created_at: "2026-12-02T10:00:00Z", buyer_kind: "public", source: "prize", total_cents: 3090, currency: "EUR", invoice_ref: null, attention: null },
  ],
  limit: 200,
  quick: { release: 1, failed: 0, review: 0, held: 1 },
  quick_labels: { release: "wartet auf Freigabe", failed: "Fehler", review: "Prüffall", held: "angehalten" },
  status_labels: { failed: "Fehler", awaiting_release: "wartet auf Freigabe", awaiting_payment: "wartet auf Zahlung" },
  source_labels: { buyer: "Käufer", club: "Verein", prize: "Gewinn" },
  buyer_kind_labels: { member: "Mitglied", public: "öffentlich" },
  products: [{ id: "p1", title: "Shirt" }],
};

const DETAIL = {
  order: { id: "o1", status: "failed", status_version: 3, frozen: { items_cents: 2000, markup_cents: 0, shipping_cents: 590, total_cents: 2590 },
    billing_address: { name: "Testperson Eins", street: "Probegasse 1", zip: "1010", city: "Wien", country: "AT" },
    shipping_address: { recipient: "Testperson Zwei", street: "Musterweg 2", zip: "8010", city: "Graz", country: "AT" },
    attention: { reason: "Printful hat den Auftrag angehalten." }, invoice_ref: "RE-1", printful_external_id: "x1" },
  number: "LSW-AAAA000001", payment_label: "bezahlt", dolibarr_url: "https://erp.example.test/compta/facture/card.php?facid=2",
  items: [{ id: "i1", position: 1, quantity: 1, product_title: "Shirt", variant_display: "Schwarz / M", sku: "S-M", unit_price_cents: 2000, markup_cents: 0, line_total_cents: 2000, gamertag: "Leo", print_files: [{ placement: "front", file_id: "f1", kind: "personal", url: "/api/shop/print-files/a/druck.png" }] }],
  actions: [{ target: "awaiting_release", label: "Erneut versuchen (zurück in die Freigabe)" }, { target: "cancelled", label: "Stornieren" }],
  events: [{ id: "e1", kind: "order.placed", at: "2026-12-01T10:00:00Z", data: {} }],
  status_labels: LIST.status_labels, precheck: null,
};

function show(path = "/admin/shop/orders") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/admin/shop/orders" element={<AdminShopOrdersPage />} />
        <Route path="/admin/shop/orders/:orderId" element={<AdminShopOrdersPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => vi.clearAllMocks());

test("Liste mit Schnellfiltern, ohne Anschriften; ein Schnellfilter fragt den Server", async () => {
  apiMock.get.mockResolvedValue({ data: LIST });
  show();
  expect(await screen.findByTestId("shop-order-row-o1")).toHaveTextContent("LSW-AAAA000001");
  expect(screen.getByTestId("shop-order-attention-o1")).toHaveTextContent("angehalten");
  expect(screen.getByTestId("shop-order-row-o2")).toHaveTextContent("Gewinn");
  expect(screen.getByTestId("shop-orders-quick-held")).toHaveTextContent("1");
  expect(screen.queryByText(/Testperson/)).toBeNull();
  await fireEvent.click(screen.getByTestId("shop-orders-quick-held"));
  await waitFor(() => expect(apiMock.get).toHaveBeenLastCalledWith("/admin/shop/orders", { params: { quick: "held" } }));
});

test("Schnellfilter aus der Adresse (Startseite) und Zeitraum rückwärts", async () => {
  apiMock.get.mockResolvedValue({ data: LIST });
  show("/admin/shop/orders?quick=release");
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/admin/shop/orders", { params: { quick: "release" } }));
  expect(await screen.findByTestId("shop-orders-quick-release")).toHaveAttribute("aria-pressed", "true");
  fireEvent.change(screen.getByTestId("shop-orders-from"), { target: { value: "2026-05-02" } });
  fireEvent.change(screen.getByTestId("shop-orders-to"), { target: { value: "2026-05-01" } });
  expect(await screen.findByTestId("shop-orders-backwards")).toBeInTheDocument();
  expect(screen.getByTestId("shop-orders-csv")).toBeDisabled();
});

test("Einzelansicht: Anschriften, Rechnung mit Link, Dateien, Aktion mit Grund und Version", async () => {
  apiMock.get.mockResolvedValue({ data: DETAIL });
  apiMock.post.mockResolvedValue({ data: {} });
  show("/admin/shop/orders/o1");
  expect(await screen.findByTestId("shop-order-detail")).toBeInTheDocument();
  expect(apiMock.get).toHaveBeenCalledWith("/admin/shop/orders/o1");
  expect(screen.getByTestId("shop-order-addresses")).toHaveTextContent("Testperson Eins");
  expect(screen.getByTestId("shop-order-dolibarr")).toHaveAttribute("href", DETAIL.dolibarr_url);
  expect(screen.getByTestId("shop-order-invoice")).toHaveTextContent("RE-1 · bezahlt");
  expect(screen.getByTestId("shop-order-item-1")).toHaveTextContent("Gamertag „Leo“");
  expect(screen.getByTestId("shop-order-attention")).toHaveTextContent("angehalten");

  // Ohne Grund geht nichts hinaus.
  fireEvent.submit(screen.getByTestId("shop-order-action-awaiting_release-form"));
  expect(await screen.findByTestId("shop-order-action-awaiting_release-hint")).toBeInTheDocument();
  expect(apiMock.post).not.toHaveBeenCalled();
  fireEvent.change(screen.getByTestId("shop-order-action-awaiting_release-reason"), { target: { value: "Printful hat freigegeben" } });
  fireEvent.submit(screen.getByTestId("shop-order-action-awaiting_release-form"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/shop/orders/o1/action",
    { target: "awaiting_release", reason: "Printful hat freigegeben", expected_version: 3 }));
});

test("Notiz mit Erledigen der Markierung", async () => {
  apiMock.get.mockResolvedValue({ data: DETAIL });
  apiMock.post.mockResolvedValue({ data: {} });
  show("/admin/shop/orders/o1");
  fireEvent.change(await screen.findByTestId("shop-order-note-text"), { target: { value: "Mit Printful telefoniert" } });
  fireEvent.click(screen.getByTestId("shop-order-note-resolve"));
  fireEvent.click(screen.getByTestId("shop-order-note-save"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/shop/orders/o1/notes", { text: "Mit Printful telefoniert", resolve_attention: true }));
});

test("Unbekannte Bestellung zeigt den Fehler", async () => {
  apiMock.get.mockRejectedValue({ response: { status: 404, data: { detail: "Bestellung nicht gefunden." } } });
  show("/admin/shop/orders/gibts-nicht");
  expect(await screen.findByTestId("shop-order-error")).toHaveTextContent("nicht gefunden");
});

test("Rückfrage an den Käufer (#1722): je Anlass ein Knopf, schon gefragt ist gesperrt, der Verlauf nennt den Anlass", async () => {
  const topics = [
    { key: "address", label: "Anschrift unvollständig", asked_at: null },
    { key: "gamertag", label: "Gamertag nicht bestätigt", asked_at: "2026-12-02T09:00:00Z" },
  ];
  const asked = { ...DETAIL, query_topics: topics.map((topic) => ({ ...topic, asked_at: topic.asked_at || "2026-12-03T09:00:00Z" })),
    events: [...DETAIL.events, { id: "e2", kind: "order.query", at: "2026-12-03T09:00:00Z", data: { topic: "address" } }] };
  apiMock.get.mockResolvedValueOnce({ data: { ...DETAIL, query_topics: topics } }).mockResolvedValue({ data: asked });
  apiMock.post.mockResolvedValue({ data: {} });
  show("/admin/shop/orders/o1");
  const address = await screen.findByTestId("shop-order-query-address");
  expect(screen.getByTestId("shop-order-query-gamertag")).toBeDisabled();
  fireEvent.click(address);
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/shop/orders/o1/query", { topic: "address" }));
  await waitFor(() => expect(screen.getByTestId("shop-order-query-address")).toBeDisabled());
  expect(screen.getByTestId("shop-order-event-order.query")).toHaveTextContent("Rückfrage an den Käufer");
  expect(screen.getByTestId("shop-order-event-order.query")).toHaveTextContent("Anschrift unvollständig");
});

test("ohne Anlässe vom Server gibt es keinen Abschnitt Rückfrage", async () => {
  apiMock.get.mockResolvedValue({ data: DETAIL });
  show("/admin/shop/orders/o1");
  await screen.findByTestId("shop-order-detail");
  expect(screen.queryByTestId("shop-order-query")).toBeNull();
});
