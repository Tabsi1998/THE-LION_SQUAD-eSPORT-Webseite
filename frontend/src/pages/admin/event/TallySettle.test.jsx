import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Strichliste abrechnen (#3328): eine Bestätigung löst aus, was die Vorschau zeigt; Getränkekonten und Grenze für die Kasse.

const apiMock = { get: vi.fn(), post: vi.fn(), put: vi.fn() };
const confirmMock = vi.fn(() => Promise.resolve(true));
vi.mock("@/lib/api", () => ({ api: apiMock }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => confirmMock }));

const { TallySettle } = await import("./TallySettle");
const { TallyAccounts } = await import("./TallyAccounts");

const PLAN = {
  closed: true, can_settle: true, token: "gesehener-stand", reason_text: "", invoice_hint: "", invoice_from_cents: 500, settled_at: null,
  rows: [
    { key: "door:1", name: "Tante Erna", tag: "", action: "onsite", cents: 350, credit: false, lines: [] },
    { key: "user:1", name: "Paula", tag: "", action: "invoice", cents: 1050, credit: false, lines: [{ label: "Bier 0,5", quantity: 3, total_cents: 1050 }] },
    { key: "user:2", name: "Max", tag: "", action: "carry_debt", cents: 350, credit: false, lines: [] },
    { key: "user:3", name: "Lena", tag: "", action: "carry_credit", cents: 200, credit: true, lines: [] },
  ],
};

beforeEach(() => vi.clearAllMocks());

test("zeigt je Person, was passiert, und schickt den gesehenen Stand nach einer Bestätigung", async () => {
  apiMock.get.mockResolvedValue({ data: PLAN });
  apiMock.post.mockResolvedValue({ data: { ...PLAN, rows: [], can_settle: false, settled_at: "2027-01-01T10:00:00Z" } });
  const settled = vi.fn();
  render(<TallySettle base="/admin/events/e1/tally" refresh="x" onSettled={settled} />);
  expect(await screen.findByTestId("tally-settle-invoice")).toHaveTextContent("3 × Bier 0,5");
  expect(screen.getByTestId("tally-settle-onsite")).toHaveTextContent("Tante Erna");
  fireEvent.click(screen.getByTestId("tally-settle-go"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e1/tally/settlement", { token: PLAN.token }));
  expect(confirmMock.mock.calls[0][0].description).toContain("1 Rechnung über 10,50 €. 3,50 € Offenes kommen auf die nächste Liste. 2,00 € Guthaben kommen auf die nächste Liste.");
  expect(await screen.findByTestId("tally-settle-done")).toHaveTextContent("alle sind ausgeglichen");
  expect(settled).toHaveBeenCalled();
});

test("ohne Ja passiert nichts; hat sich etwas geändert, lädt die Vorschau neu", async () => {
  apiMock.get.mockResolvedValue({ data: PLAN });
  confirmMock.mockResolvedValueOnce(false);
  render(<TallySettle base="/b" refresh="x" />);
  fireEvent.click(await screen.findByTestId("tally-settle-go"));
  await waitFor(() => expect(confirmMock).toHaveBeenCalled());
  expect(apiMock.post).not.toHaveBeenCalled();
  apiMock.post.mockRejectedValue({ response: { status: 409, data: { detail: "Inzwischen hat sich etwas geändert." } } });
  fireEvent.click(screen.getByTestId("tally-settle-go"));
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledTimes(2));
});

test("vor dem Abschließen nur der Hinweis, kein Knopf", async () => {
  apiMock.get.mockResolvedValue({ data: { ...PLAN, closed: false, can_settle: false, reason_text: "Erst die Liste abschließen, dann abrechnen." } });
  render(<TallySettle base="/b" refresh="x" />);
  expect(await screen.findByTestId("tally-settle-early")).toHaveTextContent("ab 5,00 €");
  expect(screen.queryByTestId("tally-settle-go")).toBeNull();
});

test("haben alle bar bezahlt, schickt derselbe Knopf noch die Aufstellungen", async () => {
  apiMock.get.mockResolvedValue({ data: { ...PLAN, rows: [], notices: 2 } });
  apiMock.post.mockResolvedValue({ data: { ...PLAN, rows: [], notices: 0, can_settle: false } });
  render(<TallySettle base="/b" refresh="x" />);
  expect(await screen.findByTestId("tally-settle-notices")).toHaveTextContent("(2 Personen)");
  fireEvent.click(screen.getByTestId("tally-settle-go"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalled());
  expect(confirmMock.mock.calls[0][0].description).toContain("2 Personen bekommen die Aufstellung");
});

test("Getränkekonten mit Stand und einstellbarer Grenze", async () => {
  const view = { rows: [{ key: "user:3", name: "Lena", cents: 200, event_id: "e1" }, { key: "user:2", name: "Max", cents: -350, event_id: "e1" }], credit_cents: 200, open_cents: 350, invoice_from_cents: 500 };
  apiMock.get.mockResolvedValue({ data: view });
  apiMock.put.mockResolvedValue({ data: { ...view, invoice_from_cents: 750 } });
  render(<MemoryRouter><TallyAccounts /></MemoryRouter>);
  expect(await screen.findByTestId("tally-account-user:3")).toHaveTextContent("Guthaben 2,00 €");
  expect(screen.getByTestId("tally-account-user:2")).toHaveTextContent("offen 3,50 €");
  expect(screen.getByTestId("tally-accounts-save")).toBeDisabled();
  fireEvent.change(screen.getByTestId("tally-accounts-limit"), { target: { value: "7,50" } });
  fireEvent.click(screen.getByTestId("tally-accounts-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/admin/tallies/accounts", { invoice_from_cents: 750 }));
});
