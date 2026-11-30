import { fireEvent, render, screen, waitFor } from "@testing-library/react";

// Getränke-Strichliste in der Verwaltung (#2616): an/aus, Getränke aus Dolibarr oder gekennzeichnet von Hand, Summen mit
// „bezahlt“ (mit dem gesehenen Betrag), Abschluss, Terminal-Link nur einmal sichtbar.

const apiMock = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
const toastMock = { success: vi.fn(), error: vi.fn() };
const confirmMock = vi.fn(() => Promise.resolve(true));
vi.mock("@/lib/api", () => ({ api: apiMock }));
vi.mock("sonner", () => ({ toast: toastMock }));
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => confirmMock, usePrompt: () => vi.fn(() => Promise.resolve("Grund")) }));

const { EventTallyPanel } = await import("./EventTallyPanel");

const VIEW = {
  enabled: true, status: "open", closed_at: null, closed_by_name: "", can_manage: true, window: "open", window_text: "",
  drinks: [{ id: "d1", name: "Bier 0,5", price_cents: 350, active: true, source: "dolibarr", product_id: 31, product_ref: "BIER", price_taken_at: "2026-12-30T10:00:00Z", marks: 3 },
    { id: "d2", name: "Glühwein", price_cents: 450, active: true, source: "manual", product_id: null, product_ref: "", price_taken_at: "2026-12-30T10:00:00Z", marks: 0 }],
  guests: [{ key: "user:u1", kind: "user", kind_label: "Angemeldet", name: "Paula", registered: true, count: 2, total_cents: 700, paid_cents: 0,
    balance_cents: 700, overpaid_cents: 0, pay_status: "open", pay_label: "Offen", paid_at: null, paid_by_name: "", tag: "", revoked_count: 1 }],
  totals: { total_cents: 700, paid_cents: 0, open_cents: 700, marks: 2, guests: 1, open_guests: 1 },
  terminals: [],
};

beforeEach(() => vi.clearAllMocks());

function respond({ view = VIEW, products = { available: true, source: "goods", complete: true, limit: 1000, products: [{ id: 31, label: "Bier 0,5", amount_cents: 350, kind: "product" }, { id: 32, label: "Spritzer", amount_cents: 250, kind: "product" }] } } = {}) {
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url.endsWith("/products") ? products : view }));
}

test("Auswahl aus allen Waren nennt den Grund aus dem Server", async () => {
  respond({ products: { available: true, source: "goods", complete: true, limit: 1000, products: [],
    source_note: "Dolibarr gibt die Produkt-Kategorien nicht heraus – dem Website-Benutzer in Dolibarr fehlt das Recht „Kategorien lesen“." } });
  render(<EventTallyPanel eventId="e1" />);
  expect(await screen.findByTestId("tally-admin-product-source")).toHaveTextContent("fehlt das Recht „Kategorien lesen“");
});

test("aus: nur der Schalter und ein Satz, was er tut", async () => {
  respond({ view: { ...VIEW, enabled: false } });
  apiMock.put.mockResolvedValue({ data: VIEW });
  render(<EventTallyPanel eventId="e1" />);
  const toggle = await screen.findByTestId("tally-admin-enabled");
  expect(toggle).not.toBeChecked();
  expect(screen.queryByTestId("tally-admin-drinks")).toBeNull();
  fireEvent.click(toggle);
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/admin/events/e1/tally", { enabled: true }));
  expect(await screen.findByTestId("tally-admin-drinks")).toBeInTheDocument();
});

test("Getränke: aus Dolibarr ohne die schon gewählten, Herkunft sichtbar, Summen und bezahlt", async () => {
  respond();
  apiMock.post.mockResolvedValue({ data: VIEW });
  apiMock.put.mockResolvedValue({ data: {} });
  render(<EventTallyPanel eventId="e1" />);
  const select = await screen.findByTestId("tally-admin-product");
  expect([...select.options].map((option) => option.textContent)).toEqual(["– Produkt wählen –", "Spritzer · 2,50 €"]);
  expect(screen.getByTestId("tally-admin-drink-d1")).toHaveTextContent("aus Dolibarr · BIER");
  expect(screen.getByTestId("tally-admin-drink-d2")).toHaveTextContent("eigener Eintrag (nicht aus Dolibarr)");
  fireEvent.change(select, { target: { value: "32" } });
  fireEvent.click(screen.getByTestId("tally-admin-product-add"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e1/tally/drinks", { product_id: 32 }));
  expect(screen.getByTestId("tally-admin-totals")).toHaveTextContent("Gesamt 7,00 € · bezahlt 0,00 € · offen 7,00 €");
  fireEvent.click(screen.getByTestId("tally-admin-paid-user:u1"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/admin/events/e1/tally/guests/user%3Au1/paid", { paid: true, amount_cents: 700 }));
});

test("ohne Dolibarr ein klarer Hinweis und der eigene Eintrag gleich offen", async () => {
  respond({ products: { available: false, reason_text: "Dolibarr ist nicht eingerichtet – Getränke gehen dann nur als eigener Eintrag mit Name und Preis.", products: [] } });
  apiMock.post.mockResolvedValue({ data: VIEW });
  render(<EventTallyPanel eventId="e1" />);
  const notice = await screen.findByTestId("tally-admin-dolibarr-off");
  expect(notice).toHaveTextContent("nicht eingerichtet");
  expect(notice.className).toContain("text-warn");
  fireEvent.change(screen.getByTestId("tally-admin-manual-name"), { target: { value: "Punsch" } });
  fireEvent.change(screen.getByTestId("tally-admin-manual-price"), { target: { value: "3,5" } });
  fireEvent.click(screen.getByTestId("tally-admin-manual-add"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e1/tally/drinks", { name: "Punsch", price: "3,5" }));
});

test("Abschließen fragt nach und nennt den offenen Betrag; ein Terminal-Link steht nur einmal da", async () => {
  respond();
  apiMock.post.mockImplementation((url) => Promise.resolve({ data: url.endsWith("/terminals")
    ? { id: "t1", label: "Tablet Bar", path: "/display/event/e1/strichliste?key=abc" } : { ...VIEW, status: "closed" } }));
  render(<EventTallyPanel eventId="e1" />);
  fireEvent.click(await screen.findByTestId("tally-admin-close"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e1/tally/close"));
  expect(confirmMock.mock.calls[0][0].description).toContain("Offen sind 7,00 €");
  // Fabian, 30.11.: der Abschluss widerruft alle Terminal-Links - das sagt die Rückfrage.
  expect(confirmMock.mock.calls[0][0].description).toContain("Alle Terminal-Links werden dabei widerrufen");
  expect(await screen.findByTestId("tally-admin-reopen")).toBeInTheDocument();
  fireEvent.change(screen.getByTestId("tally-admin-terminal-label"), { target: { value: "Tablet Bar" } });
  fireEvent.click(screen.getByTestId("tally-admin-terminal-create"));
  expect(await screen.findByTestId("tally-admin-terminal-url")).toHaveTextContent("/display/event/e1/strichliste?key=abc");
});

test("Finanzen allein: Summen, bezahlt und CSV - keine Getränke, keine Terminals, kein Abschluss, keine Korrektur", async () => {
  respond({ view: { ...VIEW, can_manage: false, terminals: [] } });
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url.endsWith("/marks")
    ? { key: "user:u1", name: "Paula", marks: [{ id: "m1", drink_name: "Bier", price_cents: 350, created_at: "2026-12-31T20:00:00Z", via: "web", via_label: "Handy/Website", can_revoke: true, revoked_at: null }] }
    : url.endsWith("/products") ? { available: true, products: [] } : { ...VIEW, can_manage: false, terminals: [] } }));
  render(<EventTallyPanel eventId="e1" />);
  expect(await screen.findByTestId("tally-admin-cashier")).toBeInTheDocument();
  expect(screen.queryByTestId("tally-admin-enabled")).toBeNull();
  expect(screen.queryByTestId("tally-admin-drinks")).toBeNull();
  expect(screen.queryByTestId("tally-admin-terminals")).toBeNull();
  expect(screen.queryByTestId("tally-admin-close")).toBeNull();
  expect(apiMock.get).not.toHaveBeenCalledWith("/admin/events/e1/tally/products");
  expect(screen.getByTestId("tally-admin-paid-user:u1")).not.toBeDisabled();
  fireEvent.click(screen.getByTestId("tally-admin-open-user:u1"));
  expect(await screen.findByTestId("tally-admin-marks-user:u1")).toHaveTextContent("Bier");
  expect(screen.queryByTestId("tally-admin-revoke-m1")).toBeNull();
  expect(screen.queryByTestId("tally-admin-add-user:u1")).toBeNull();
});

test("Zurückgenommene Striche stehen je Person; die Auswahl aus Dolibarr lässt sich durchsuchen", async () => {
  respond();
  render(<EventTallyPanel eventId="e1" />);
  expect(await screen.findByTestId("tally-admin-guest-user:u1")).toHaveTextContent("1 zurückgenommen");
  // Die Produkte kommen in einem zweiten Abruf nach der Strichliste - darauf warten, nicht sofort abfragen.
  expect(await screen.findByTestId("tally-admin-product-source")).toHaveTextContent("Alle verkäuflichen Waren");
  fireEvent.change(screen.getByTestId("tally-admin-product-search"), { target: { value: "spri" } });
  expect([...screen.getByTestId("tally-admin-product").options].map((option) => option.textContent)).toEqual(["– Produkt wählen –", "Spritzer · 2,50 €"]);
  fireEvent.change(screen.getByTestId("tally-admin-product-search"), { target: { value: "cola" } });
  expect(screen.getByTestId("tally-admin-product").options).toHaveLength(1);
});

test("Begleitpersonen stehen mit „Begleitung von …“ in der Kasse - ohne doppelten Hinweis", async () => {
  respond({ view: { ...VIEW, guests: [...VIEW.guests, { ...VIEW.guests[0], key: "companion:c1", kind: "companion", kind_label: "Begleitung",
    name: "Gast Anna", tag: "Begleitung von Paula", revoked_count: 0 }] } });
  render(<EventTallyPanel eventId="e1" />);
  const row = await screen.findByTestId("tally-admin-guest-companion:c1");
  expect(row).toHaveTextContent("Gast Anna (Begleitung von Paula)");
  expect(row).not.toHaveTextContent("· Begleitung");
});

