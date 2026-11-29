import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";

// Anmeldungen & Einlass (#1372): Suche, Filter „noch nicht da“, Einchecken mit „Rückgängig“, Nachrücken und
// „Nachricht an alle“ mit Vorschau und Bestätigung. Namen und Adressen sind erfunden.

const apiMock = { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, API_BASE: "", formatApiError: (value) => value }));
vi.mock("@/context/AuthContext", () => ({ useAuth: () => ({ user: { id: "s1" } }) }));
vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/components/tls/Breadcrumbs", () => ({ Breadcrumbs: () => null }));
vi.mock("@/hooks/useLiveRefresh", () => ({ useLiveRefresh: () => {} }));
vi.mock("@/hooks/useDocumentTitle", () => ({ useDocumentTitle: () => {} }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
const confirmMock = vi.fn(async () => true);
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => confirmMock }));
const { toast } = await import("sonner");
const EventLeadPage = (await import("./EventLeadPage")).default;

const ROWS = [
  { id: "r1", display_name: "Max Mustermann", status: "checked_in", companion_count: 0, seat_count: 1, email_masked: "m***@example.test" },
  { id: "r2", display_name: "Paula Brünner", status: "registered", companion_count: 1, seat_count: 2, email_masked: "p***@example.test", has_note: true },
  { id: "r3", display_name: "Zoë Adler", status: "registered", companion_count: 0, seat_count: 1, email_masked: "z***@example.test" },
  { id: "r4", display_name: "Ella Wartend", status: "waitlist", companion_count: 0, seat_count: 1, email_masked: "e***@example.test" },
];
const VIEW = {
  event: { id: "e1", slug: "herbst-lan", name: "Herbst-LAN", max_participants: 10, allow_companions: true, max_companions_per_registration: 2 },
  counts: {}, registrations: ROWS, can_message: true, message_recipients: 3, messages: [],
};

function renderLead(view = VIEW) {
  apiMock.get.mockResolvedValue({ data: view });
  return render(
    <MemoryRouter initialEntries={["/events/herbst-lan/leitung"]}>
      <Routes><Route path="/events/:slug/leitung" element={<EventLeadPage />} /></Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  apiMock.get.mockReset();
  apiMock.post.mockReset();
  apiMock.patch.mockReset();
  toast.success.mockReset();
  toast.error.mockReset();
});

test("startet bei „noch nicht da“, Zähler „1 von 3 da“, Suche nach dem Namen", async () => {
  renderLead();
  expect(await screen.findByTestId("event-lead-counter")).toHaveTextContent("1 von 3 da");
  expect(apiMock.get).toHaveBeenCalledWith("/events/herbst-lan/lead", { params: { filter: "all" } });
  expect(screen.getByTestId("event-lead-filter-open")).toHaveAttribute("aria-pressed", "true");
  expect(screen.getByTestId("event-lead-filter-open")).toHaveTextContent("Noch nicht da (2)");
  expect(screen.getByTestId("event-lead-row-r2")).toBeInTheDocument();
  expect(screen.queryByTestId("event-lead-row-r1")).toBeNull();

  fireEvent.change(screen.getByTestId("event-lead-search"), { target: { value: "zoe" } });
  expect(screen.queryByTestId("event-lead-row-r2")).toBeNull();
  expect(screen.getByTestId("event-lead-row-r3")).toBeInTheDocument();

  fireEvent.change(screen.getByTestId("event-lead-search"), { target: { value: "" } });
  fireEvent.click(screen.getByTestId("event-lead-filter-waitlist"));
  expect(screen.getByTestId("event-lead-moveup-r4")).toHaveTextContent("Nachrücken");
  fireEvent.click(screen.getByTestId("event-lead-filter-all"));
  expect(screen.getAllByTestId(/^event-lead-row-/)).toHaveLength(4);
});

test("„Da“ checkt ein, der Zähler stimmt sofort, „Rückgängig“ setzt zurück", async () => {
  apiMock.patch.mockResolvedValue({ data: {} });
  renderLead();
  fireEvent.click(await screen.findByTestId("event-lead-checkin-r2"));
  expect(screen.getByTestId("event-lead-counter")).toHaveTextContent("2 von 3 da");
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/events/e1/registrations/r2", { status: "checked_in" }));
  expect(await screen.findByTestId("event-lead-undo-bar")).toHaveTextContent("Paula Brünner ist da.");

  fireEvent.click(screen.getByTestId("event-lead-undo-last"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenLastCalledWith("/events/e1/registrations/r2", { status: "registered" }));
  expect(screen.queryByTestId("event-lead-undo-bar")).toBeNull();
});

test("Nachrücken ohne freien Platz: der Server lehnt ab, die Liste bleibt", async () => {
  apiMock.patch.mockRejectedValue({ response: { status: 400, data: { detail: "Kapazität wäre überschritten" } } });
  renderLead();
  fireEvent.click(await screen.findByTestId("event-lead-filter-waitlist"));
  fireEvent.click(screen.getByTestId("event-lead-moveup-r4"));
  await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Kapazität wäre überschritten"));
  expect(screen.getByTestId("event-lead-row-r4")).toHaveAttribute("data-status", "waitlist");
});

test("Details zeigen die Adresse nur gekürzt und holen die Notiz je Person", async () => {
  renderLead();
  const view = { data: VIEW };
  apiMock.get.mockImplementation((url) => Promise.resolve(url.endsWith("/lead/registrations/r2") ? { data: { id: "r2", note: "komme später", internal_note: null } } : view));
  expect(screen.queryByText("komme später")).toBeNull();
  fireEvent.click(await screen.findByTestId("event-lead-name-r2"));
  const [details] = screen.getAllByTestId("event-lead-details");
  expect(within(details).getByTestId("event-lead-mail")).toHaveTextContent("p***@example.test");
  await waitFor(() => expect(details).toHaveTextContent("komme später"));
  expect(apiMock.get).toHaveBeenCalledWith("/events/e1/lead/registrations/r2");
});

test("„Rückgängig“ nur im Fenster nach dem Einchecken - danach nicht mehr in der Zeile", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    apiMock.patch.mockResolvedValue({ data: {} });
    renderLead();
    // Schon vorher Eingecheckte haben keinen Knopf „Rückgängig“.
    fireEvent.click(await screen.findByTestId("event-lead-filter-here"));
    expect(screen.queryByTestId("event-lead-undo-r1")).toBeNull();
    fireEvent.click(screen.getByTestId("event-lead-filter-open"));
    apiMock.get.mockResolvedValue({ data: { ...VIEW, registrations: ROWS.map((row) => (row.id === "r3" ? { ...row, status: "checked_in" } : row)) } });
    fireEvent.click(screen.getByTestId("event-lead-checkin-r3"));
    await screen.findByTestId("event-lead-undo-bar");
    fireEvent.click(screen.getByTestId("event-lead-filter-here"));
    expect(screen.getByTestId("event-lead-undo-r3")).toBeInTheDocument();
    await vi.advanceTimersByTimeAsync(11000);
    await waitFor(() => expect(screen.queryByTestId("event-lead-undo-bar")).toBeNull());
    expect(screen.queryByTestId("event-lead-undo-r3")).toBeNull();
  } finally {
    vi.useRealTimers();
  }
});

test("Nachricht an alle: Vorlage, Vorschau der Empfänger, erst nach Bestätigung senden", async () => {
  apiMock.post.mockResolvedValue({ data: { recipient_count: 3, notified: 3, mails: 2 } });
  renderLead();
  fireEvent.click(await screen.findByTestId("event-lead-message-open"));
  expect(screen.getByTestId("event-lead-message-preview")).toHaveTextContent("Geht an 3 Angemeldete – je Person einmal");
  expect(screen.getByTestId("event-lead-message-next")).toBeDisabled();

  fireEvent.click(screen.getByText("Der Parkplatz ist gesperrt – bitte den Hintereingang nehmen."));
  expect(screen.getByTestId("event-lead-message-text")).toHaveValue("Der Parkplatz ist gesperrt – bitte den Hintereingang nehmen.");
  fireEvent.click(screen.getByTestId("event-lead-message-next"));
  expect(apiMock.post).not.toHaveBeenCalled();
  expect(screen.getByTestId("event-lead-message-confirm")).toHaveTextContent("Wirklich an 3 Personen senden?");

  fireEvent.click(screen.getByTestId("event-lead-message-send"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/events/e1/lead/message", { text: "Der Parkplatz ist gesperrt – bitte den Hintereingang nehmen.", confirm_count: 3 }));
  await waitFor(() => expect(screen.queryByTestId("event-lead-message")).toBeNull());
  expect(toast.success).toHaveBeenCalledWith("Gesendet an 3 Personen.");
});

test("„1 Platz frei“: Hinweis mit der Warteliste, nachrücken geht nur per Knopf", async () => {
  apiMock.patch.mockResolvedValue({ data: {} });
  const rows = ROWS.map((row) => (row.id === "r3" ? { ...row, status: "cancelled" } : row));
  // Plätze: Max 1 + Paula 2 = 3 von 4, also einer frei.
  renderLead({ ...VIEW, event: { ...VIEW.event, max_participants: 4 }, registrations: rows });
  const hint = await screen.findByTestId("event-lead-free-hint");
  expect(hint).toHaveTextContent("1 Platz frei · 1 auf der Warteliste");
  expect(hint).toHaveTextContent("Als Nächste: Ella Wartend");
  expect(apiMock.patch).not.toHaveBeenCalled();

  fireEvent.click(screen.getByTestId("event-lead-free-open"));
  fireEvent.click(screen.getByTestId("event-lead-moveup-r4"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/events/e1/registrations/r4", { status: "registered" }));
  expect(toast.success).toHaveBeenCalledWith("Ella Wartend ist nachgerückt und bekommt Bescheid.");
});

test("„Storniert“ erst nach der Rückfrage, sie nennt Rechnung und Nachricht; „Zurück“ ändert nichts", async () => {
  apiMock.patch.mockResolvedValue({ data: {} });
  renderLead();
  fireEvent.click(await screen.findByTestId("event-lead-name-r3"));
  const [details] = screen.getAllByTestId("event-lead-details");

  confirmMock.mockResolvedValueOnce(false);
  fireEvent.change(within(details).getByTestId("event-lead-status"), { target: { value: "cancelled" } });
  await waitFor(() => expect(confirmMock).toHaveBeenCalled());
  const question = confirmMock.mock.calls[0][0];
  expect(question.title).toBe("Anmeldung stornieren?");
  expect(question.description).toContain("Rechnungsaufträge werden storniert");
  expect(question.description).toContain("Die Person bekommt eine Nachricht.");
  expect(apiMock.patch).not.toHaveBeenCalled();
  expect(within(details).getByTestId("event-lead-status")).toHaveValue("registered");

  confirmMock.mockResolvedValueOnce(true);
  fireEvent.change(within(details).getByTestId("event-lead-status"), { target: { value: "no_show" } });
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/events/e1/registrations/r3", { status: "no_show" }));
  expect(toast.success).toHaveBeenCalledWith("Zoë Adler: Nicht erschienen. Die Person bekommt Bescheid.");
});

test("„Warteliste“ und „Angemeldet“ brauchen keine Rückfrage", async () => {
  confirmMock.mockClear();
  apiMock.patch.mockResolvedValue({ data: {} });
  renderLead();
  fireEvent.click(await screen.findByTestId("event-lead-name-r3"));
  const [details] = screen.getAllByTestId("event-lead-details");
  fireEvent.change(within(details).getByTestId("event-lead-status"), { target: { value: "waitlist" } });
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/events/e1/registrations/r3", { status: "waitlist" }));
  expect(confirmMock).not.toHaveBeenCalled();
});

test("Interne Notiz: eintragen, speichern, leeren", async () => {
  apiMock.patch.mockResolvedValue({ data: {} });
  renderLead();
  fireEvent.click(await screen.findByTestId("event-lead-name-r3"));
  const [details] = screen.getAllByTestId("event-lead-details");
  expect(within(details).queryByTestId("event-lead-internal-note-save")).toBeNull();
  expect(within(details).getByTestId("event-lead-internal-note-hint")).toHaveTextContent("bei einer Datenauskunft wird sie mitgeliefert");

  fireEvent.change(within(details).getByTestId("event-lead-internal-note"), { target: { value: "  zahlt an der Tür " } });
  fireEvent.click(within(details).getByTestId("event-lead-internal-note-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/events/e1/registrations/r3", { internal_note: "zahlt an der Tür" }));
  await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Notiz gespeichert."));
  await waitFor(() => expect(within(details).queryByTestId("event-lead-internal-note-save")).toBeNull());

  fireEvent.change(within(details).getByTestId("event-lead-internal-note"), { target: { value: "" } });
  fireEvent.click(within(details).getByTestId("event-lead-internal-note-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/events/e1/registrations/r3", { internal_note: null }));
});

test("Bestehende interne Notiz steht im Feld", async () => {
  apiMock.get.mockImplementation((url) => Promise.resolve(url.endsWith("/lead/registrations/r2") ? { data: { id: "r2", note: null, internal_note: "Rollstuhlplatz" } } : { data: VIEW }));
  render(
    <MemoryRouter initialEntries={["/events/herbst-lan/leitung"]}>
      <Routes><Route path="/events/:slug/leitung" element={<EventLeadPage />} /></Routes>
    </MemoryRouter>,
  );
  fireEvent.click(await screen.findByTestId("event-lead-name-r2"));
  const [details] = screen.getAllByTestId("event-lead-details");
  await waitFor(() => expect(within(details).getByTestId("event-lead-internal-note")).toHaveValue("Rollstuhlplatz"));
});

test("CSV: lädt die Liste des gewählten Filters", async () => {
  URL.createObjectURL = vi.fn(() => "blob:liste");
  URL.revokeObjectURL = vi.fn();
  const click = vi.spyOn(window.HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  try {
    apiMock.get.mockResolvedValue({ data: VIEW });
    renderLead();
    fireEvent.click(await screen.findByTestId("event-lead-filter-here"));
    fireEvent.click(screen.getByTestId("event-lead-csv"));
    await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/events/herbst-lan/lead/export.csv", { params: { filter: "here" }, responseType: "blob" }));
    await waitFor(() => expect(click).toHaveBeenCalled());

    apiMock.get.mockRejectedValueOnce(new Error("kaputt"));
    fireEvent.click(screen.getByTestId("event-lead-csv"));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Die Liste ließ sich nicht herunterladen."));
  } finally {
    click.mockRestore();
  }
});

test("Person an der Tür: Name genügt, Hinweis bei gleichem Namen, Ablehnung bleibt im Fenster", async () => {
  renderLead({ ...VIEW, can_add_walk_in: true });
  fireEvent.click(await screen.findByTestId("event-lead-walkin-open"));
  expect(screen.getByTestId("event-lead-walkin-save")).toBeDisabled();

  fireEvent.change(screen.getByTestId("event-lead-walkin-name"), { target: { value: "zoe adler" } });
  expect(screen.getByTestId("event-lead-walkin-twin")).toHaveTextContent("„Zoë Adler“ steht schon in der Liste");

  apiMock.post.mockRejectedValueOnce({ response: { status: 400, data: { detail: "Das Event ist voll." } } });
  fireEvent.click(screen.getByTestId("event-lead-walkin-save"));
  await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Das Event ist voll."));
  expect(screen.getByTestId("event-lead-walkin")).toBeInTheDocument();

  apiMock.post.mockResolvedValueOnce({ data: { id: "w1", display_name: "Gast Neu", status: "checked_in", walk_in: true } });
  fireEvent.change(screen.getByTestId("event-lead-walkin-name"), { target: { value: " Gast Neu " } });
  fireEvent.change(screen.getByTestId("event-lead-walkin-companions"), { target: { value: "1" } });
  fireEvent.click(screen.getByTestId("event-lead-walkin-save"));
  await waitFor(() => expect(apiMock.post).toHaveBeenLastCalledWith("/events/e1/lead/walk-in", { display_name: "Gast Neu", companion_count: 1 }));
  await waitFor(() => expect(screen.queryByTestId("event-lead-walkin")).toBeNull());
  expect(toast.success).toHaveBeenCalledWith("Gast Neu ist da.");
});

test("Person an der Tür: ohne Freigabe vom Server kein Knopf; Eintrag ohne Konto ist gekennzeichnet", async () => {
  renderLead({ ...VIEW, registrations: [...ROWS, { id: "w1", display_name: "Gast Tür", status: "registered", seat_count: 1, companion_count: 0, walk_in: true }] });
  fireEvent.click(await screen.findByTestId("event-lead-name-w1"));
  expect(screen.queryByTestId("event-lead-walkin-open")).toBeNull();
  expect(screen.getByTestId("event-lead-row-w1")).toHaveTextContent("An der Tür");
  const [details] = screen.getAllByTestId("event-lead-details");
  expect(within(details).getByTestId("event-lead-walkin-note")).toHaveTextContent("ohne Konto und ohne Preis");
  // Niemand bekommt eine Nachricht: die Rückfrage sagt das auch nicht.
  fireEvent.change(within(details).getByTestId("event-lead-status"), { target: { value: "cancelled" } });
  await waitFor(() => expect(confirmMock).toHaveBeenCalled());
  expect(confirmMock.mock.lastCall[0].description).not.toContain("Nachricht");
});

test("Eintrag an der Tür: Name berichtigen und löschen; Anmeldungen mit Konto bieten das nicht an", async () => {
  apiMock.patch.mockResolvedValue({ data: {} });
  apiMock.delete.mockReset();
  apiMock.delete.mockResolvedValue({ data: { ok: true } });
  renderLead({ ...VIEW, registrations: [...ROWS, { id: "w1", display_name: "Gast Falsch", status: "registered", seat_count: 1, companion_count: 0, walk_in: true }] });
  fireEvent.click(await screen.findByTestId("event-lead-name-r3"));
  expect(within(screen.getAllByTestId("event-lead-details")[0]).queryByTestId("event-lead-walkin-edit")).toBeNull();

  fireEvent.click(screen.getByTestId("event-lead-name-w1"));
  const [details] = screen.getAllByTestId("event-lead-details");
  expect(within(details).queryByTestId("event-lead-walkin-edit-save")).toBeNull();
  fireEvent.change(within(details).getByTestId("event-lead-walkin-edit-name"), { target: { value: " Gast Richtig " } });
  fireEvent.click(within(details).getByTestId("event-lead-walkin-edit-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/events/e1/lead/walk-in/w1", { display_name: "Gast Richtig" }));
  await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Name geändert."));

  confirmMock.mockResolvedValueOnce(false);
  fireEvent.click(within(details).getByTestId("event-lead-walkin-delete"));
  await waitFor(() => expect(confirmMock.mock.lastCall[0].title).toBe("Eintrag löschen?"));
  expect(apiMock.delete).not.toHaveBeenCalled();
  confirmMock.mockResolvedValueOnce(true);
  fireEvent.click(within(details).getByTestId("event-lead-walkin-delete"));
  await waitFor(() => expect(apiMock.delete).toHaveBeenCalledWith("/events/e1/lead/walk-in/w1"));
  await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Eintrag gelöscht."));
});

test("voll: kein Hinweis auf einen freien Platz", async () => {
  renderLead({ ...VIEW, event: { ...VIEW.event, max_participants: 4 } });
  expect(await screen.findByTestId("event-lead-counter")).toBeInTheDocument();
  expect(screen.queryByTestId("event-lead-free-hint")).toBeNull();
});

test("ohne Recht: Hinweis statt Liste", async () => {
  apiMock.get.mockRejectedValue({ response: { status: 403, data: { detail: "Für diesen Bereich fehlt dir die Berechtigung." } } });
  render(
    <MemoryRouter initialEntries={["/events/herbst-lan/leitung"]}>
      <Routes><Route path="/events/:slug/leitung" element={<EventLeadPage />} /></Routes>
    </MemoryRouter>,
  );
  expect(await screen.findByTestId("event-lead-denied")).toHaveTextContent("Für diesen Bereich fehlt dir die Berechtigung.");
});

// #2412: „Nachricht an alle“ und „Person an der Tür“ sind echte Dialoge - Fokus hinein, Tab bleibt drin, die Liste
// dahinter ist gesperrt, Escape schließt und gibt den Fokus an den Knopf zurück.
test.each([
  ["event-lead-message-open", "event-lead-message"],
  ["event-lead-walkin-open", "event-lead-walkin"],
])("Tastatur: %s öffnet einen Dialog mit Fokus, Sperre und Rückgabe", async (openId, dialogId) => {
  const user = userEvent.setup();
  renderLead({ ...VIEW, can_add_walk_in: true });
  const opener = await screen.findByTestId(openId);
  await user.click(opener);
  const dialog = screen.getByTestId(dialogId);
  expect(dialog).toContainElement(document.activeElement);
  expect(opener.closest("[inert]")).not.toBeNull();
  for (let i = 0; i < 6; i += 1) {
    await user.tab();
    expect(dialog).toContainElement(document.activeElement);
  }
  await user.keyboard("{Escape}");
  expect(screen.queryByTestId(dialogId)).toBeNull();
  expect(opener.closest("[inert]")).toBeNull();
  expect(opener).toHaveFocus();
});

test("„Person an der Tür“: der Fokus steht gleich im Namensfeld", async () => {
  const user = userEvent.setup();
  renderLead({ ...VIEW, can_add_walk_in: true });
  await user.click(await screen.findByTestId("event-lead-walkin-open"));
  expect(screen.getByTestId("event-lead-walkin-name")).toHaveFocus();
});

// Begleitpersonen mit Namen (#2615): die Zeile nennt sie für den Einlass, die Details entfernen sie einzeln - die Zahl
// allein lässt sich dort nicht mehr ändern.
test("Begleitpersonen mit Namen: in der Zeile genannt, einzeln entfernen statt Zahl ändern", async () => {
  apiMock.delete.mockResolvedValue({ data: {} });
  const named = { id: "r9", display_name: "Paula Muster", status: "registered", companion_count: 2, seat_count: 3,
    companions: [{ id: "c1", name: "Gast Anna" }, { id: "c2", name: "Gast Ben" }] };
  renderLead({ ...VIEW, registrations: [...ROWS, named] });
  expect(await screen.findByTestId("event-lead-name-r9")).toHaveTextContent("+2 Begleitpersonen: Gast Anna, Gast Ben");
  fireEvent.click(screen.getByTestId("event-lead-name-r9"));
  const [details] = screen.getAllByTestId("event-lead-details");
  expect(within(details).queryByTestId("event-lead-companions-plus")).toBeNull();
  expect(within(details).getByTestId("event-lead-companion-list")).toHaveTextContent("Gast Ben");
  confirmMock.mockResolvedValueOnce(false);
  fireEvent.click(within(details).getByTestId("event-lead-companion-remove-c2"));
  await waitFor(() => expect(confirmMock.mock.lastCall[0].title).toBe("Begleitung entfernen?"));
  expect(apiMock.delete).not.toHaveBeenCalled();
  confirmMock.mockResolvedValueOnce(true);
  fireEvent.click(within(details).getByTestId("event-lead-companion-remove-c2"));
  await waitFor(() => expect(apiMock.delete).toHaveBeenCalledWith("/events/e1/registrations/r9/companions/c2"));
  await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Begleitung entfernt."));
});

// An der Tür (#2615, Review 11): eine Begleitung nachtragen; ein verknüpftes Konto lösen.
test("Begleitung an der Tür nachtragen und eine Konto-Verknüpfung lösen", async () => {
  apiMock.post.mockResolvedValue({ data: {} });
  apiMock.delete.mockResolvedValue({ data: {} });
  const named = { id: "r9", display_name: "Paula Muster", status: "registered", companion_count: 1, seat_count: 2,
    companions: [{ id: "c1", name: "Gast Anna", account_linked: true }] };
  renderLead({ ...VIEW, registrations: [...ROWS, named] });
  fireEvent.click(await screen.findByTestId("event-lead-name-r9"));
  const [details] = screen.getAllByTestId("event-lead-details");
  expect(within(details).getByTestId("event-lead-companion-c1")).toHaveTextContent("Konto verknüpft");
  fireEvent.change(within(details).getByTestId("event-lead-companion-add-name"), { target: { value: " Gast Neu " } });
  fireEvent.click(within(details).getByTestId("event-lead-companion-add-save"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/events/e1/registrations/r9/companions", { name: "Gast Neu" }));
  await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Begleitung eingetragen."));
  confirmMock.mockResolvedValueOnce(true);
  fireEvent.click(within(details).getByTestId("event-lead-companion-unlink-c1"));
  await waitFor(() => expect(apiMock.delete).toHaveBeenCalledWith("/events/e1/registrations/r9/companions/c1/account"));
});

test("Höchstzahl erreicht oder Altbestand mit Zahl: kein Nachtragen", async () => {
  const full = { id: "r8", display_name: "Max Voll", status: "registered", companion_count: 2, seat_count: 3,
    companions: [{ id: "c1", name: "Gast A" }, { id: "c2", name: "Gast B" }] };
  renderLead({ ...VIEW, registrations: [...ROWS, full] });
  fireEvent.click(await screen.findByTestId("event-lead-name-r8"));
  expect(within(screen.getAllByTestId("event-lead-details")[0]).queryByTestId("event-lead-companion-add")).toBeNull();
  fireEvent.click(screen.getByTestId("event-lead-name-r2"));
  expect(within(screen.getAllByTestId("event-lead-details")[0]).queryByTestId("event-lead-companion-add")).toBeNull();
});
