import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";

// Bestellseite des Käufers: Rückfragen des Vereins (#1722) stehen oben, ohne wer gefragt hat. Erfundene Daten.

const apiMock = { get: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (_err, fallback) => fallback }));
vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/components/tls/InvoiceTransfer", () => ({ TransferLines: () => null, TransferQr: () => null }));

const { default: ShopOrderPage } = await import("./ShopOrderPage");

const ORDER = {
  id: "o-1", status: "awaiting_payment", status_label: "wartet auf Zahlung", created_at: "2026-12-01T10:00:00Z", items: [],
  amounts: { items_cents: 2000, shipping_cents: 590, total_cents: 2590, currency: "EUR" },
  billing_address: null, shipping_address: null,
  payment: { method: "transfer", amount_cents: 2590, reference: "LSW-AAAA000001", due_date: "2026-12-15", due_days: 14,
    bank: null, transfer: null, bank_note: "Die Bankdaten stehen auf deiner Rechnung.", note: "Versand nach Zahlung." },
  terms: { version: "entwurf", draft: true },
};

function show(order) {
  apiMock.get.mockResolvedValue({ data: order });
  return render(
    <MemoryRouter initialEntries={["/shop/bestellung/o-1"]}>
      <Routes><Route path="/shop/bestellung/:orderId" element={<ShopOrderPage />} /></Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => vi.clearAllMocks());

test("eine Rückfrage des Vereins steht mit Anlass und Text auf der Bestellung", async () => {
  show({ ...ORDER, queries: [{ topic: "address", label: "Anschrift unvollständig", text: "Bitte melde dich beim Verein.", at: "2026-12-02T10:00:00Z" }] });
  expect(await screen.findByTestId("order-queries")).toHaveTextContent("Rückfrage vom Verein");
  expect(screen.getByTestId("order-query-address")).toHaveTextContent("Anschrift unvollständig – Bitte melde dich beim Verein.");
});

test("ohne Rückfrage bleibt der Abschnitt weg", async () => {
  show({ ...ORDER, queries: [] });
  await screen.findByTestId("order-payment");
  expect(screen.queryByTestId("order-queries")).toBeNull();
});

test("eine Sendung zeigt Versanddienst, Tracking-Link und voraussichtliche Zustellung (#1720)", async () => {
  show({ ...ORDER, status: "shipped", queries: [], shipments: [{ carrier: "DHL", tracking_number: "TEST123",
    tracking_url: "https://track.example/TEST123", estimated_delivery: "2026-12-12" }] });
  expect(await screen.findByTestId("order-shipments")).toHaveTextContent("DHL · TEST123");
  expect(screen.getByTestId("order-shipment-link-0")).toHaveAttribute("href", "https://track.example/TEST123");
  expect(screen.getByTestId("order-shipment-when-0")).toHaveTextContent("voraussichtlich da am Sa 12. Dezember");
});

test("wie Printful v2 meldet: Versandtag ohne Versanddienst, danach der Zustelltag", async () => {
  show({ ...ORDER, status: "shipped", queries: [], shipments: [{ tracking_number: "TEST0000000001",
    tracking_url: "https://track.example/TEST0000000001", shipped_at: "2026-12-04T14:30:00Z" }] });
  expect(await screen.findByTestId("order-shipment-0")).toHaveTextContent("TEST0000000001");
  expect(screen.getByTestId("order-shipment-when-0")).toHaveTextContent("Verschickt am Fr 4. Dezember");
  cleanup();
  show({ ...ORDER, status: "delivered", queries: [], shipments: [{ tracking_number: "TEST0000000001", delivered: true,
    shipped_at: "2026-12-04T14:30:00Z", delivered_at: "2026-12-07T09:00:00Z" }] });
  expect(await screen.findByTestId("order-shipment-when-0")).toHaveTextContent("Zugestellt am Mo 7. Dezember");
});

test("mehrere Pakete heißen „Deine Sendungen“", async () => {
  show({ ...ORDER, status: "shipped", queries: [], shipments: [{ carrier: "DHL", tracking_number: "A1" },
    { carrier: "DPD", tracking_number: "B2" }] });
  expect(await screen.findByRole("heading", { name: "Deine Sendungen" })).toBeInTheDocument();
  expect(screen.getByTestId("order-shipment-1")).toHaveTextContent("DPD · B2");
});

test("ohne Sendung bleibt der Abschnitt weg", async () => {
  show({ ...ORDER, queries: [], shipments: [] });
  await screen.findByTestId("order-payment");
  expect(screen.queryByTestId("order-shipments")).toBeNull();
});
