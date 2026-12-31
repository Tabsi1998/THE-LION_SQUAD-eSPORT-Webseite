import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";

// Getränke-Strichliste in der Verwaltung (#2616): an/aus, Getränke aus Dolibarr oder gekennzeichnet von Hand, Summen mit
// „bezahlt“ (mit dem gesehenen Betrag), Abschluss, Terminal-Link nur einmal sichtbar.

const apiMock = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
const toastMock = { success: vi.fn(), error: vi.fn() };
const confirmMock = vi.fn(() => Promise.resolve(true));
vi.mock("@/lib/api", () => ({ api: apiMock, resolveMediaUrl: (url) => url || "" }));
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

test("Bilder der Getränke: Herkunft, Hinweis in Warnfarbe, Upload nur bei eigenen Einträgen (#2634)", async () => {
  toastMock.warning = vi.fn();
  const drinks = [
    { ...VIEW.drinks[0], image_url: "/api/static/uploads/bier.png", image_source: "dolibarr", image_file: "bier.png", image_taken_at: "2026-12-30T10:00:00Z", image_issue: null, image_issue_text: "", image_note_text: "" },
    { ...VIEW.drinks[1], image_url: null, image_issue: null, image_issue_text: "" },
    { id: "d3", name: "Spritzer", price_cents: 250, active: true, source: "dolibarr", product_id: 32, product_ref: "SPRITZER", marks: 0, image_url: null,
      image_issue: "svg", image_issue_text: "Das Bild ist ein SVG – das geht aus Sicherheitsgründen nicht. Bitte als PNG oder WebP hinterlegen. Das Getränk steht ohne Bild da." },
  ];
  const view = { ...VIEW, drinks };
  respond({ view });
  apiMock.post.mockResolvedValue({ data: { ...view, image_notice: "Das Bild ist größer als 1 MB – bitte verkleinern, 512 × 512 px reichen. Das Getränk steht ohne Bild da." } });
  apiMock.delete.mockResolvedValue({ data: view });
  render(<EventTallyPanel eventId="e1" />);
  expect(await screen.findByTestId("tally-admin-drink-image-d1")).toHaveAttribute("data-image", "bild");
  expect(screen.getByTestId("tally-admin-drink-image-line-d1")).toHaveTextContent("Bild aus Dolibarr (bier.png)");
  expect(screen.getByTestId("tally-admin-drink-image-d2")).toHaveAttribute("data-image", "platzhalter");
  expect(screen.getByTestId("tally-admin-drink-image-line-d2")).toHaveTextContent("ohne Bild – optional hochladen");
  const issue = screen.getByTestId("tally-admin-drink-image-issue-d3");
  expect(issue).toHaveTextContent("SVG");
  expect(issue.className).toContain("text-warn");
  // Hochladen gibt es nur beim eigenen Eintrag - Dolibarr-Getränke bekommen ihr Bild aus Dolibarr.
  expect(screen.queryByTestId("tally-admin-drink-upload-d1")).toBeNull();
  const file = new File([new Uint8Array([137, 80, 78, 71])], "gluehwein.png", { type: "image/png" });
  fireEvent.change(screen.getByTestId("tally-admin-drink-upload-d2"), { target: { files: [file] } });
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e1/tally/drinks/d2/image", expect.any(FormData), { headers: { "Content-Type": "multipart/form-data" } }));
  expect(apiMock.post.mock.calls[0][1].get("file")).toBe(file);
  await waitFor(() => expect(toastMock.warning).toHaveBeenCalledWith(expect.stringContaining("1 MB")));
  // Aus Dolibarr hinzufügen: das Bild kommt mit, die Vorgabe steht dabei.
  expect(await screen.findByTestId("tally-admin-product-source")).toHaveTextContent("512 × 512 px");
});

test("eigener Eintrag mit Bild: erst das Getränk, dann das Bild an genau dieses Getränk (#2634)", async () => {
  respond({ products: { available: false, reason_text: "Dolibarr ist nicht eingerichtet.", products: [] } });
  // Review K2: das neue Getränk steht nicht zwingend am Ende (etwa wenn gleichzeitig ein weiteres dazukam) - es zählt die
  // Kennung, die der Server nennt.
  const added = { ...VIEW, drink_id: "d9", drinks: [{ id: "d9", name: "Punsch", price_cents: 350, active: true, source: "manual", marks: 0, image_url: null },
    ...VIEW.drinks, { id: "d10", name: "Tee", price_cents: 200, active: true, source: "manual", marks: 0, image_url: null }] };
  apiMock.post.mockResolvedValue({ data: added });
  render(<EventTallyPanel eventId="e1" />);
  fireEvent.change(await screen.findByTestId("tally-admin-manual-name"), { target: { value: "Punsch" } });
  fireEvent.change(screen.getByTestId("tally-admin-manual-price"), { target: { value: "3,5" } });
  const file = new File([new Uint8Array([82, 73, 70, 70])], "punsch.webp", { type: "image/webp" });
  fireEvent.change(screen.getByTestId("tally-admin-manual-image"), { target: { files: [file] } });
  expect(screen.getByTestId("tally-admin-manual-image-name")).toHaveTextContent("punsch.webp");
  fireEvent.click(screen.getByTestId("tally-admin-manual-add"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e1/tally/drinks/d9/image", expect.any(FormData), expect.anything()));
  expect(apiMock.post.mock.calls[0]).toEqual(["/admin/events/e1/tally/drinks", { name: "Punsch", price: "3,5" }]);
  expect(screen.getByTestId("tally-admin-manual-image-name")).toHaveTextContent("ohne Bild");
});

test("die Kasse sieht bei jedem Strich klein das Bild des Getränks (#2634)", async () => {
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url.endsWith("/marks")
    ? { key: "user:u1", name: "Paula", marks: [{ id: "m1", drink_id: "d1", drink_name: "Bier", drink_image_url: "/api/static/uploads/bier.png", price_cents: 350, created_at: "2026-12-31T20:00:00Z", via: "web", via_label: "Handy/Website", revoked_at: null },
      { id: "m2", drink_id: "d2", drink_name: "Glühwein", drink_image_url: null, price_cents: 450, created_at: "2026-12-31T20:05:00Z", via: "web", via_label: "Handy/Website", revoked_at: null }] }
    : { ...VIEW, can_manage: false } }));
  render(<EventTallyPanel eventId="e1" />);
  fireEvent.click(await screen.findByTestId("tally-admin-open-user:u1"));
  const marks = await screen.findByTestId("tally-admin-marks-user:u1");
  const pictures = marks.querySelectorAll(".tally-drink-img");
  expect(pictures).toHaveLength(2);
  expect(pictures[0].getAttribute("data-image")).toBe("bild");
  expect(pictures[1].getAttribute("data-image")).toBe("platzhalter");
});

const STOCK_VIEW = {
  ...VIEW,
  drinks: [{ ...VIEW.drinks[0], stock: { qty: 12, available: 10, pending: 1, failed: 1, read_at: "2026-12-31T20:00:00Z" } }, VIEW.drinks[1]],
  stock: { active: true, warehouse_id: 7, warehouse_label: "Bar", reason: null, reason_text: "", read_at: "2026-12-31T20:00:00Z", pending: 1, failed: 1,
    moves: [{ id: "s1", drink_name: "Bier 0,5", direction: "out", direction_label: "Abbuchen −1", state: "failed", state_label: "fehlgeschlagen",
      error_text: "Dolibarr lehnt die Buchung ab – meist zu wenig Bestand im Lager.", created_at: "2026-12-31T20:01:00Z", attempts: 1 }] },
};

test("Bestand (#2655): Lager wählen, Stand je Getränk genau, fehlgeschlagene Buchungen erneut senden", async () => {
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url.endsWith("/products") ? { available: false, products: [] }
    : url.endsWith("/warehouses") ? { available: true, warehouses: [{ id: 7, label: "Bar", place: "Vereinsheim" }, { id: 9, label: "Keller", place: "" }] } : STOCK_VIEW }));
  apiMock.post.mockResolvedValue({ data: STOCK_VIEW });
  apiMock.put.mockResolvedValue({ data: STOCK_VIEW });
  render(<EventTallyPanel eventId="e1" />);
  expect(await screen.findByTestId("tally-admin-stock-state")).toHaveTextContent("Lager „Bar“");
  const line = screen.getByTestId("tally-admin-stock-drink-d1");
  expect(line).toHaveTextContent("verfügbar 10");
  expect(line).toHaveTextContent("12 in Dolibarr");
  expect(line).toHaveTextContent("1 offen");
  expect(line).toHaveTextContent("1 fehlgeschlagen");
  expect(screen.queryByTestId("tally-admin-stock-drink-d2")).toBeNull();
  expect(screen.getByTestId("tally-admin-stock-moves")).toHaveTextContent("zu wenig Bestand");
  fireEvent.click(screen.getByTestId("tally-admin-stock-resend"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e1/tally/stock/resend"));
  fireEvent.click(screen.getByTestId("tally-admin-stock-refresh"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e1/tally/stock/refresh"));
  fireEvent.click(screen.getByTestId("tally-admin-stock-pick"));
  const select = await screen.findByTestId("tally-admin-warehouse");
  expect([...select.options].map((option) => option.textContent)).toEqual(["– ohne Bestand –", "Bar · Vereinsheim", "Keller"]);
  fireEvent.change(select, { target: { value: "9" } });
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/admin/events/e1/tally/warehouse", { warehouse_id: 9 }));
});

test("Bestand (#2655): ohne Recht steht der Grund da; die Kasse sieht ihn, wählt aber kein Lager", async () => {
  const view = { ...VIEW, can_manage: false, stock: { active: false, warehouse_id: 7, warehouse_label: "Bar", reason: "write_forbidden",
    reason_text: "Dolibarr nimmt keine Lagerbewegungen an – dem Website-Benutzer in Dolibarr fehlt das Recht „Warenlager erstellen/bearbeiten“.", pending: 0, failed: 0, moves: [] } };
  respond({ view });
  render(<EventTallyPanel eventId="e1" />);
  expect(await screen.findByTestId("tally-admin-stock-reason")).toHaveTextContent("Warenlager erstellen/bearbeiten");
  expect(screen.queryByTestId("tally-admin-stock-pick")).toBeNull();
  expect(screen.queryByTestId("tally-admin-stock-resend")).toBeNull();
});

test("Bestand (#2655): fehlt ein Recht, lassen sich die vorgemerkten Buchungen trotzdem erneut senden", async () => {
  for (const reason of ["read_forbidden", "write_forbidden"]) {
    const view = { ...VIEW, stock: { active: false, warehouse_id: 7, warehouse_label: "Bar", reason, reason_text: "Recht fehlt.",
      pending: 0, failed: 2, moves: [] } };
    respond({ view });
    const { unmount } = render(<EventTallyPanel eventId="e1" />);
    expect(await screen.findByTestId("tally-admin-stock-resend")).toBeEnabled();
    unmount();
  }
});

test("Bestand (#2655): die Seite lädt im Takt nach, solange sie sichtbar ist, und sagt, wie frisch der Stand ist", async () => {
  vi.useFakeTimers({ now: new Date("2026-12-31T20:00:30Z"), toFake: ["setInterval", "clearInterval", "Date"] });
  let visibility = "visible";
  vi.spyOn(document, "visibilityState", "get").mockImplementation(() => visibility);
  try {
    const later = { ...STOCK_VIEW, drinks: [{ ...STOCK_VIEW.drinks[0], stock: { ...STOCK_VIEW.drinks[0].stock, available: 9 } }, VIEW.drinks[1]],
      stock: { ...STOCK_VIEW.stock, read_at: "2026-12-31T20:00:55Z" } };
    let view = { ...STOCK_VIEW, stock: { ...STOCK_VIEW.stock, read_at: "2026-12-31T20:00:10Z" } };
    apiMock.get.mockImplementation((url) => Promise.resolve({ data: url.endsWith("/products") ? { available: false, products: [] } : view }));
    const loads = () => apiMock.get.mock.calls.filter(([url]) => url === "/admin/events/e1/tally").length;
    render(<EventTallyPanel eventId="e1" />);
    expect(await screen.findByTestId("tally-admin-stock-read", {}, { timeout: 3000 })).toHaveTextContent("gelesen vor 20 s");
    expect(loads()).toBe(1);
    // Der Takt entsteht erst im Effekt nach dem Anzeigen - sonst läuft die Uhr unten manchmal an ihm vorbei.
    await act(async () => {});
    view = later;
    await act(async () => { vi.advanceTimersByTime(30000); });
    await waitFor(() => expect(screen.getByTestId("tally-admin-stock-drink-d1")).toHaveTextContent("verfügbar 9"), { timeout: 3000 });
    expect(screen.getByTestId("tally-admin-stock-read")).toHaveTextContent("gelesen vor 5 s");
    expect(loads()).toBe(2);
    // Versteckter Tab: kein Nachladen.
    visibility = "hidden";
    await act(async () => { document.dispatchEvent(new Event("visibilitychange")); vi.advanceTimersByTime(120000); });
    expect(loads()).toBe(2);
    // Wieder sichtbar: sofort der aktuelle Stand.
    visibility = "visible";
    await act(async () => { document.dispatchEvent(new Event("visibilitychange")); });
    expect(loads()).toBe(3);
  } finally {
    vi.useRealTimers();
    vi.restoreAllMocks();
  }
});
test("Zahlungen (#2633, Teil 3): jede Zahlung eine Zeile, Storno mit Grund, stornierte bleiben stehen", async () => {
  const payments = [
    { id: "p2", cents: 200, paid_at: "2026-12-31T21:00:00Z", paid_by_name: "Kassier", revoked_at: null, revoked_by_name: "", revoke_reason: "", can_revoke: true },
    { id: "p1", cents: 700, paid_at: "2026-12-31T20:30:00Z", paid_by_name: "Kassier", revoked_at: "2026-12-31T20:40:00Z", revoked_by_name: "Kassier", revoke_reason: "doppelt", can_revoke: false },
  ];
  const guest = { ...VIEW.guests[0], count: 3, total_cents: 900, paid_cents: 200, balance_cents: 700, payment_count: 1, paid_by_name: "Kassier", paid_at: "2026-12-31T21:00:00Z" };
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url.endsWith("/marks")
    ? { key: "user:u1", name: "Paula", marks: [], payments }
    : url.endsWith("/products") ? { available: true, products: [] } : { ...VIEW, guests: [{ ...guest, payment_count: 2, paid_cents: 900, balance_cents: 0, pay_status: "paid" }] } }));
  apiMock.post.mockResolvedValue({ data: { key: "user:u1", name: "Paula", marks: [], payments: payments.map((row) => ({ ...row, revoked_at: row.revoked_at || "2026-12-31T21:10:00Z", can_revoke: false })) } });
  render(<EventTallyPanel eventId="e1" />);
  expect(await screen.findByTestId("tally-admin-guest-user:u1")).toHaveTextContent("bezahlt 9,00 € in 2 Zahlungen (zuletzt Kassier");
  fireEvent.click(screen.getByTestId("tally-admin-open-user:u1"));
  const list = await screen.findByTestId("tally-admin-payments-user:u1");
  expect(list).toHaveTextContent("2,00 € bezahlt");
  expect(screen.getByTestId("tally-admin-payment-p1")).toHaveTextContent("Grund: doppelt");
  expect(screen.queryByTestId("tally-admin-payment-revoke-p1")).toBeNull();
  fireEvent.click(screen.getByTestId("tally-admin-payment-revoke-p2"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e1/tally/guests/user%3Au1/payments/p2/revoke", { reason: "Grund" }));
  await waitFor(() => expect(screen.queryByTestId("tally-admin-payment-revoke-p2")).toBeNull());
});

test("CSV alle Zahlungen (#2633, Teil 3)", async () => {
  respond();
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url.endsWith("/export") ? new Blob(["x"]) : url.endsWith("/products") ? { available: true, products: [] } : VIEW }));
  URL.createObjectURL = vi.fn(() => "blob:x");
  URL.revokeObjectURL = vi.fn();
  render(<EventTallyPanel eventId="e1" />);
  fireEvent.click(await screen.findByTestId("tally-admin-export-payments"));
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/admin/events/e1/tally/export", { params: { view: "payments" }, responseType: "blob" }));
});

test("Kassieren: freier Betrag wird Guthaben, der Rest lässt sich auszahlen", async () => {
  const detail = { key: "user:u1", name: "Paula", marks: [], payments: [], count: 2, total_cents: 700, paid_cents: 0, balance_cents: 700, overpaid_cents: 0, pay_status: "open" };
  const after = { ...detail, paid_cents: 2000, balance_cents: 0, overpaid_cents: 1300, pay_status: "paid", payments: [{ id: "p1", cents: 2000, payout: false, paid_at: "2026-12-31T21:00:00Z", can_revoke: true }] };
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url.endsWith("/marks") ? detail : url.endsWith("/products") ? { available: true, products: [] } : VIEW }));
  apiMock.post.mockResolvedValueOnce({ data: after }).mockResolvedValueOnce({ data: { ...after, paid_cents: 700, overpaid_cents: 0,
    payments: [{ id: "p2", cents: -1300, payout: true, paid_at: "2026-12-31T22:00:00Z", can_revoke: true }, ...after.payments] } });
  render(<EventTallyPanel eventId="e1" />);
  fireEvent.click(await screen.findByTestId("tally-admin-open-user:u1"));
  const amount = await screen.findByTestId("tally-admin-cash-amount-user:u1");
  const take = screen.getByTestId("tally-admin-cash-in-user:u1");
  expect(take).toBeDisabled();
  fireEvent.click(screen.getByTestId("tally-admin-cash-open-user:u1"));
  expect(amount).toHaveValue("7,00");
  expect(screen.getByTestId("tally-admin-cash-hint-user:u1")).toHaveTextContent("alles bezahlt");
  fireEvent.change(amount, { target: { value: "5" } });
  expect(screen.getByTestId("tally-admin-cash-hint-user:u1")).toHaveTextContent("noch 2,00 € offen");
  fireEvent.click(screen.getByTestId("tally-admin-cash-2000-user:u1"));
  expect(screen.getByTestId("tally-admin-cash-hint-user:u1")).toHaveTextContent("13,00 € Guthaben");
  fireEvent.click(take);
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e1/tally/guests/user%3Au1/payments", { direction: "in", cents: 2000, tap_id: expect.any(String) }));
  fireEvent.click(await screen.findByTestId("tally-admin-cash-out-user:u1"));
  await waitFor(() => expect(apiMock.post).toHaveBeenLastCalledWith("/admin/events/e1/tally/guests/user%3Au1/payments", { direction: "out", cents: 1300, tap_id: expect.any(String) }));
  expect(await screen.findByTestId("tally-admin-payment-p2")).toHaveTextContent("13,00 € Guthaben ausgezahlt");
  expect(screen.queryByTestId("tally-admin-cash-out-user:u1")).toBeNull();
});

test("Jemand ohne Anmeldung: hinzufügen, gleicher Name fragt nach, danach ist die Person gleich offen", async () => {
  const blank = { key: "door:r9", name: "Toni", marks: [], payments: [], count: 0, total_cents: 0, paid_cents: 0, balance_cents: 0, overpaid_cents: 0, pay_status: "none" };
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url.endsWith("/marks") ? blank : url.endsWith("/products") ? { available: true, products: [] } : VIEW }));
  const added = { ...VIEW, guest_key: "door:r9", guests: [...VIEW.guests, { ...VIEW.guests[0], key: "door:r9", kind: "door", name: "Toni", count: 0, total_cents: 0, pay_status: "none" }] };
  apiMock.post.mockResolvedValue({ data: added });
  render(<EventTallyPanel eventId="e1" />);
  fireEvent.change(await screen.findByTestId("tally-admin-guest-name"), { target: { value: "paula" } });
  confirmMock.mockResolvedValueOnce(false);
  fireEvent.click(screen.getByTestId("tally-admin-guest-add"));
  await waitFor(() => expect(confirmMock).toHaveBeenCalledTimes(1));
  expect(apiMock.post).not.toHaveBeenCalled();
  fireEvent.change(screen.getByTestId("tally-admin-guest-name"), { target: { value: " Toni " } });
  fireEvent.click(screen.getByTestId("tally-admin-guest-add"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e1/tally/guests", { name: "Toni" }));
  await waitFor(() => expect(screen.getByTestId("tally-admin-open-door:r9")).toHaveAttribute("aria-expanded", "true"));
});

test("Finanzen allein nimmt Geld ein, trägt aber niemanden ein; die Kassa nennt das Guthaben", async () => {
  respond({ view: { ...VIEW, can_manage: false, totals: { ...VIEW.totals, credit_cents: 1300, credit_guests: 1, cash_cents: 2000 } } });
  render(<EventTallyPanel eventId="e1" />);
  expect(await screen.findByTestId("tally-admin-credit")).toHaveTextContent("20,00 €, davon 13,00 € Guthaben von 1 Person");
  expect(screen.queryByTestId("tally-admin-guest-new")).toBeNull();
});

test("Störung beim Einnehmen: der zweite Versuch trägt dieselbe Kennung, damit nichts doppelt gebucht wird", async () => {
  const detail = { key: "user:u1", name: "Paula", marks: [], payments: [], count: 2, total_cents: 700, paid_cents: 0, balance_cents: 700, overpaid_cents: 0, pay_status: "open" };
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url.endsWith("/marks") ? detail : url.endsWith("/products") ? { available: true, products: [] } : VIEW }));
  apiMock.post.mockRejectedValue({ response: { status: 502, data: {} } });
  render(<EventTallyPanel eventId="e1" />);
  fireEvent.click(await screen.findByTestId("tally-admin-open-user:u1"));
  fireEvent.change(await screen.findByTestId("tally-admin-cash-amount-user:u1"), { target: { value: "20" } });
  const take = screen.getByTestId("tally-admin-cash-in-user:u1");
  fireEvent.click(take);
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledTimes(1));
  await waitFor(() => expect(take).toBeEnabled());
  fireEvent.click(take);
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledTimes(2));
  expect(apiMock.post.mock.calls[1][1].tap_id).toBe(apiMock.post.mock.calls[0][1].tap_id);
});

test("im Event-Formular: Kassieren und Hinzufügen schicken das Event nie mit ab, auch nicht mit Enter", async () => {
  const detail = { key: "user:u1", name: "Paula", marks: [], payments: [], count: 0, total_cents: 0, paid_cents: 0, balance_cents: 0, overpaid_cents: 0, pay_status: "none" };
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url.endsWith("/marks") ? detail : url.endsWith("/products") ? { available: true, products: [] } : VIEW }));
  apiMock.post.mockResolvedValue({ data: detail });
  const saveEvent = vi.fn((ev) => ev.preventDefault());
  const { container } = render(<form onSubmit={saveEvent}><EventTallyPanel eventId="e1" /></form>);
  fireEvent.click(await screen.findByTestId("tally-admin-open-user:u1"));
  const amount = await screen.findByTestId("tally-admin-cash-amount-user:u1");
  fireEvent.change(amount, { target: { value: "20" } });
  // `false`: der Tastendruck ist abgefangen, der Browser schickt also kein Formular ab.
  expect(fireEvent.keyDown(amount, { key: "Enter" })).toBe(false);
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledTimes(1));
  expect(container.querySelector("form form")).toBeNull();
  expect(saveEvent).not.toHaveBeenCalled();
});
