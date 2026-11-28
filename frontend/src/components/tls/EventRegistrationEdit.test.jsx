import { fireEvent, render, screen, waitFor } from "@testing-library/react";

// Die eigene Event-Anmeldung ändern (#2113, L-A3): nur mit `can_edit`, nur die geänderten Felder gehen an den Server,
// ein Fehler steht im Formular. Erfundene Daten.

const apiMock = { patch: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (error, fallback) => error?.response?.data?.detail || fallback }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const { EventRegistrationEdit } = await import("./EventRegistrationEdit");

const EVENT = { id: "e-1", allow_companions: true, max_companions_per_registration: 3 };

// Begleitpersonen mit Namen (#2615): je Person eine Zeile.
function addCompanions(...names) {
  names.forEach((name) => {
    fireEvent.click(screen.getByTestId("event-edit-companions-add"));
    const index = screen.getAllByTestId(/^event-edit-companions-name-/).length - 1;
    fireEvent.change(screen.getByTestId(`event-edit-companions-name-${index}`), { target: { value: name } });
  });
}

beforeEach(() => {
  apiMock.patch.mockReset();
});

test("ohne `can_edit` kein Link", () => {
  const { container } = render(<EventRegistrationEdit event={EVENT} own={{ status: "registered", can_edit: false }} />);
  expect(container).toBeEmptyDOMElement();
});

test("ändern schickt nur, was sich geändert hat, und lädt danach neu", async () => {
  apiMock.patch.mockResolvedValue({ data: {} });
  const onSaved = vi.fn();
  render(<EventRegistrationEdit event={EVENT} own={{ status: "registered", can_edit: true, companion_count: 0, note: "komme mit dem Zug" }} onSaved={onSaved} />);
  fireEvent.click(screen.getByTestId("event-edit-link"));
  expect(screen.getByTestId("event-edit-note")).toHaveValue("komme mit dem Zug");
  addCompanions("Gast Anna", "Gast Ben");
  fireEvent.click(screen.getByTestId("event-edit-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/events/e-1/registrations/me",
    { companions: [{ name: "Gast Anna" }, { name: "Gast Ben" }], companion_count: 2 }));
  await waitFor(() => expect(onSaved).toHaveBeenCalledTimes(1));
  expect(screen.queryByTestId("event-edit-form")).toBeNull();
});

const OFFER = { enabled: true, currency: "EUR", positions: [
  { key: "beitrag", label: "Beitrag", amount_cents: 2000, basis: "per_person" },
  { key: "shirt", label: "Shirt", amount_cents: 1500, basis: "per_registration", optional: true },
] };

test("neue Summe vor dem Speichern: mit dem gewählten Zusatz - ohne bisherigen Preis keine Summe", () => {
  const paid = { status: "registered", can_edit: true, companion_count: 0, note: null, price: { total_cents: 3500, currency: "EUR", positions: [{ key: "beitrag" }, { key: "shirt", optional: true }] } };
  const { unmount } = render(<EventRegistrationEdit event={{ ...EVENT, offer: OFFER }} own={paid} />);
  fireEvent.click(screen.getByTestId("event-edit-link"));
  expect(screen.queryByTestId("event-edit-quote")).toBeNull();
  addCompanions("Gast Anna", "Gast Ben");
  expect(screen.getByTestId("event-edit-quote")).toHaveTextContent("Neue Summe für 3 Personen");
  expect(screen.getByTestId("event-edit-quote").textContent.replace(/\s/g, " ")).toContain("75,00");
  unmount();
  render(<EventRegistrationEdit event={{ ...EVENT, offer: OFFER }} own={{ status: "registered", can_edit: true, companion_count: 0 }} />);
  fireEvent.click(screen.getByTestId("event-edit-link"));
  addCompanions("Gast Anna", "Gast Ben");
  expect(screen.queryByTestId("event-edit-quote")).toBeNull();
});

test("mit Namen: umbenennen und entfernen gehen mit Kennung an den Server, ein leerer Name bleibt im Formular", async () => {
  apiMock.patch.mockResolvedValue({ data: {} });
  const own = { status: "registered", can_edit: true, companion_count: 2, note: null,
    companions: [{ id: "c1", name: "Gast Anna", email: "anna@gast-test.at" }, { id: "c2", name: "Gast Ben", email: null }] };
  render(<EventRegistrationEdit event={EVENT} own={own} />);
  fireEvent.click(screen.getByTestId("event-edit-link"));
  expect(screen.getByTestId("event-edit-companions-name-0")).toHaveValue("Gast Anna");
  expect(screen.getByTestId("event-edit-companions-privacy")).toHaveTextContent("Daten anderer Personen");
  fireEvent.change(screen.getByTestId("event-edit-companions-name-1"), { target: { value: " " } });
  fireEvent.click(screen.getByTestId("event-edit-save"));
  expect(await screen.findByText("Begleitperson 2: Bitte einen Namen eingeben.")).toBeInTheDocument();
  expect(apiMock.patch).not.toHaveBeenCalled();
  fireEvent.click(screen.getByTestId("event-edit-companions-remove-1"));
  fireEvent.change(screen.getByTestId("event-edit-companions-name-0"), { target: { value: "Gast Anna B." } });
  fireEvent.click(screen.getByTestId("event-edit-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/events/e-1/registrations/me",
    { companions: [{ id: "c1", name: "Gast Anna B.", email: "anna@gast-test.at" }], companion_count: 1 }));
});

test("Altbestand ohne Namen: weniger Plätze gehen ohne Namen wie bisher", async () => {
  apiMock.patch.mockResolvedValue({ data: {} });
  render(<EventRegistrationEdit event={EVENT} own={{ status: "registered", can_edit: true, companion_count: 2, note: null }} />);
  fireEvent.click(screen.getByTestId("event-edit-link"));
  expect(screen.getAllByTestId(/^event-edit-companions-name-/)).toHaveLength(2);
  fireEvent.click(screen.getByTestId("event-edit-companions-remove-0"));
  fireEvent.click(screen.getByTestId("event-edit-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/events/e-1/registrations/me", { companion_count: 1 }));
});

test("ohne Begleitpersonen am Event nur der Hinweis; ein Fehler bleibt im Formular stehen", async () => {
  apiMock.patch.mockRejectedValue(Object.assign(new Error("409"), { response: { status: 409, data: { detail: "Das Event hat schon begonnen – ändern geht jetzt nur über die Turnierleitung." } } }));
  render(<EventRegistrationEdit event={{ id: "e-1", allow_companions: false }} own={{ status: "registered", can_edit: true, companion_count: 0, note: null }} />);
  fireEvent.click(screen.getByTestId("event-edit-link"));
  expect(screen.queryByTestId("event-edit-companions")).toBeNull();
  fireEvent.change(screen.getByTestId("event-edit-note"), { target: { value: "vegetarisch" } });
  fireEvent.click(screen.getByTestId("event-edit-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/events/e-1/registrations/me", { note: "vegetarisch" }));
  await waitFor(() => expect(screen.getByTestId("event-edit-form")).toHaveTextContent("schon begonnen"));
  expect(screen.getByTestId("event-edit-form")).toBeInTheDocument();
});
