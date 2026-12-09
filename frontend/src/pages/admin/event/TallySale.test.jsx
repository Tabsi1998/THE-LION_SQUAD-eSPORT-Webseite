import { fireEvent, render, screen, waitFor } from "@testing-library/react";

// Barverkauf in Dolibarr (#2633): was gebucht wird, mit dem gesehenen Betrag; danach nur noch der Beleg.

const apiMock = { get: vi.fn(), post: vi.fn() };
const confirmMock = vi.fn(() => Promise.resolve(true));
vi.mock("@/lib/api", () => ({ api: apiMock, resolveMediaUrl: (url) => url || "" }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => confirmMock }));

const { TallySale } = await import("./TallySale");

const OPEN = {
  can_book: true, reason_text: "", amount_cents: 700, open_cents: 350, hints: [], sale: null,
  lines: [{ drink_id: "d1", name: "Bier 0,5", price_cents: 350, qty: 2 }],
  accounts: [{ id: 3, label: "Kassa", cash: true }, { id: 1, label: "Girokonto", cash: false }],
};

beforeEach(() => vi.clearAllMocks());

test("bucht den gezeigten Betrag auf die Kasse, nennt Offenes und zeigt danach den Beleg", async () => {
  apiMock.get.mockResolvedValue({ data: OPEN });
  apiMock.post.mockResolvedValue({ data: { ...OPEN, can_book: false, sale: { state: "booked", invoice_ref: "FA2612-0001", total_cents: 700, booked_at: "2026-12-31T23:00:00Z", difference_cents: 350 } } });
  render(<TallySale base="/admin/events/e1/tally" refresh="x" />);
  expect(await screen.findByTestId("tally-sale-lines")).toHaveTextContent("2 × Bier 0,5 · 7,00 €");
  fireEvent.click(screen.getByTestId("tally-sale-book"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e1/tally/sale", { account_id: 3, amount_cents: 700 }));
  expect(confirmMock.mock.calls[0][0].description).toContain("3,50 € sind noch offen");
  expect(await screen.findByTestId("tally-sale-booked")).toHaveTextContent("FA2612-0001");
  expect(screen.getByTestId("tally-sale-difference")).toHaveTextContent("+3,50 €");
  expect(screen.queryByTestId("tally-sale-book")).toBeNull();
});

test("liegt der Beleg schon da, steht das dabei - gebucht wird sein Betrag", async () => {
  apiMock.get.mockResolvedValue({ data: { ...OPEN, pending_ref: "FA2612-0001", later_cents: 350, sale: { state: "booking", error: "" } } });
  apiMock.post.mockResolvedValue({ data: OPEN });
  render(<TallySale base="/admin/events/e1/tally" refresh="x" />);
  expect(await screen.findByTestId("tally-sale-pending")).toHaveTextContent("Seither +3,50 €");
  fireEvent.click(screen.getByTestId("tally-sale-book"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e1/tally/sale", { account_id: 3, amount_cents: 700 }));
});

test("ohne Abschluss nur der Grund, kein Knopf", async () => {
  apiMock.get.mockResolvedValue({ data: { ...OPEN, can_book: false, reason_text: "Erst die Liste abschließen, dann buchen.", accounts: [] } });
  render(<TallySale base="/admin/events/e1/tally" refresh="x" />);
  expect(await screen.findByTestId("tally-sale-reason")).toHaveTextContent("abschließen");
  expect(screen.queryByTestId("tally-sale-book")).toBeNull();
});
