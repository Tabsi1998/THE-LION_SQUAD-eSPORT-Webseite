import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";

// Reiter „Check-in“ der Turnierleitung (#1161): Suche, Zähler „N von M da“, der beim Tippen sofort stimmt (und bei einem
// Fehler zurückspringt), Team-Zeilen mit Aufstellung oder Mitgliedern, offenes Startgeld als Etikett. Namen sind erfunden.

const apiMock = { get: vi.fn(), post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, API_BASE: "", formatApiError: (value) => value }));
const live = { load: null };
vi.mock("@/hooks/useLiveRefresh", () => ({ useLiveRefresh: (load) => { live.load = load; } }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn() } }));
const { CheckinBoard } = await import("./CheckinBoard");
const { toast } = await import("sonner");

const solo = (id, name, extra = {}) => ({ id, name, ingame_name: "", team_tag: "", status: "approved", checked_in: false, kind: "solo", fee: null, ...extra });

const SOLO_BOARD = {
  applies: true, team_mode: false, tournament: { id: "t1", slug: "lan-cup", self_checkin: false },
  rows: [
    solo("r1", "Anton", { status: "checked_in", checked_in: true, checked_in_at: "2026-11-14T17:04:00+00:00" }),
    solo("r2", "Zoë Ångström", { fee: "open" }),
    solo("r3", "Berta", { ingame_name: "B3rta" }),
    solo("r4", "Carl", { status: "no_show" }),
    solo("r5", "Dora", { status: "pending" }),
  ],
};

const member = (id, name, extra = {}) => ({ id, name, role: "member", leader: false, present: false, ...extra });
const TEAM_BOARD = {
  applies: true, team_mode: true, tournament: { id: "t2", slug: "team-cup", self_checkin: true },
  rows: [
    {
      id: "lsw", name: "Löwen mit einem sehr langen Teamnamen für die Turnierleitung am Einlass", team_tag: "LSW", kind: "team",
      status: "approved", checked_in: false, fee: "open", fee_cents: 5000, fee_currency: "EUR", lineup_set: false, members_present: 2,
      members: Array.from({ length: 10 }, (_, index) => member(`u${index}`, index === 7 ? "Maximilian-Alexander von Hohenzollern-Sigmaringen" : `Mitglied ${index}`,
        { leader: index === 0, present: index === 0 || index === 3 })),
    },
    {
      id: "flk", name: "Falken", team_tag: "FLK", kind: "team", status: "checked_in", checked_in: true, fee: "paid", lineup_set: true, members_present: 1,
      members: [member("a", "Ada", { role: "starter" }), member("b", "Bo", { role: "starter", present: true }), member("c", "Cy", { role: "substitute" })],
    },
  ],
};

function renderBoard(board) {
  apiMock.get.mockResolvedValue({ data: board });
  return render(<CheckinBoard slug={board.tournament.slug} tournamentId={board.tournament.id} />);
}

const counter = () => screen.getByTestId("lead-checkin-counter");

beforeEach(() => {
  apiMock.get.mockReset();
  apiMock.post.mockReset();
  toast.success.mockReset();
  toast.error.mockReset();
});

test("Zähler, Etiketten und Suche - ohne Akzente, auch nach dem Spielnamen", async () => {
  renderBoard(SOLO_BOARD);
  await screen.findByTestId("lead-checkin-list");
  expect(apiMock.get).toHaveBeenCalledWith("/tournaments/lan-cup/lead/checkin");
  expect(counter()).toHaveTextContent("1 von 5 da");
  expect(screen.getByTestId("lead-checkin-summary")).toHaveTextContent("3 fehlen noch · 1 nicht erschienen · 1 Startgeld offen");
  expect(screen.getByTestId("lead-checkin-fee-r2")).toHaveTextContent("Startgeld offen");
  expect(screen.getByTestId("lead-checkin-fee-r2")).not.toHaveTextContent("€");
  expect(screen.getByTestId("lead-checkin-row-r1")).toHaveTextContent("Da · 18:04");
  expect(screen.getByTestId("lead-checkin-row-r5")).toHaveTextContent("Freigabe offen");
  expect(screen.getByTestId("lead-checkin-row-r4")).toHaveTextContent("Nicht erschienen");
  expect(screen.getByTestId("lead-checkin-undo-r4")).toBeInTheDocument();

  fireEvent.change(screen.getByTestId("lead-checkin-search"), { target: { value: "zoe angst" } });
  expect(screen.getAllByRole("listitem")).toHaveLength(1);
  expect(screen.getByTestId("lead-checkin-row-r2")).toBeInTheDocument();
  fireEvent.change(screen.getByTestId("lead-checkin-search"), { target: { value: "b3rta" } });
  expect(screen.getByTestId("lead-checkin-row-r3")).toBeInTheDocument();
  fireEvent.change(screen.getByTestId("lead-checkin-search"), { target: { value: "niemand" } });
  expect(screen.getByTestId("lead-checkin-none")).toHaveTextContent("Niemand passt zu „niemand“.");

  fireEvent.change(screen.getByTestId("lead-checkin-search"), { target: { value: "" } });
  fireEvent.click(screen.getByTestId("lead-checkin-filter-missing"));
  expect(screen.getAllByRole("listitem").map((item) => item.dataset.testid)).toEqual(["lead-checkin-row-r2", "lead-checkin-row-r3", "lead-checkin-row-r5"]);
});

test("„Da“ zählt sofort mit und speichert über den Check-in-Weg", async () => {
  let answer;
  apiMock.post.mockImplementation(() => new Promise((resolve) => { answer = resolve; }));
  renderBoard(SOLO_BOARD);
  fireEvent.click(await screen.findByTestId("lead-checkin-here-r3"));
  // Noch keine Antwort vom Server - der Zähler stimmt trotzdem schon.
  expect(counter()).toHaveTextContent("2 von 5 da");
  expect(screen.getByTestId("lead-checkin-row-r3")).toHaveAttribute("data-status", "checked_in");
  expect(apiMock.post).toHaveBeenCalledWith("/tournaments/t1/registrations/r3/checkin", { status: "checked_in" });
  await act(async () => answer({ data: { id: "r3", status: "checked_in", checked_in_at: "2026-11-14T17:10:00+00:00" } }));
  expect(counter()).toHaveTextContent("2 von 5 da");
  expect(screen.getByTestId("lead-checkin-row-r3")).toHaveTextContent("Da · 18:10");

  apiMock.post.mockResolvedValueOnce({ data: { id: "r3", status: "approved" } });
  fireEvent.click(screen.getByTestId("lead-checkin-undo-r3"));
  await waitFor(() => expect(counter()).toHaveTextContent("1 von 5 da"));
  expect(apiMock.post).toHaveBeenLastCalledWith("/tournaments/t1/registrations/r3/checkin", { status: "approved" });
});

test("geht das Speichern schief, springt die Zeile zurück und eine Meldung sagt es", async () => {
  apiMock.post.mockRejectedValueOnce({ response: { data: { detail: "Eine Turnieraktion wird bereits verarbeitet. Bitte erneut versuchen." } } });
  renderBoard(SOLO_BOARD);
  fireEvent.click(await screen.findByTestId("lead-checkin-here-r2"));
  await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Zoë Ångström: Eine Turnieraktion wird bereits verarbeitet. Bitte erneut versuchen."));
  expect(counter()).toHaveTextContent("1 von 5 da");
  expect(screen.getByTestId("lead-checkin-row-r2")).toHaveAttribute("data-status", "approved");
});

// #1941 (F9): Nach „Nicht erschienen“ mit Nachrücken nennt die Meldung, wer von der Warteliste nachgerückt ist.
test("Nicht erschienen mit Nachrücker: die Meldung nennt den Namen", async () => {
  apiMock.post.mockResolvedValueOnce({ data: { id: "r3", status: "no_show", waitlist_moved_up: ["r9"], waitlist_moved_up_names: ["Begleitung Bea"], placement: null } });
  renderBoard(SOLO_BOARD);
  fireEvent.click(await screen.findByTestId("lead-checkin-noshow-r3"));
  await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Nicht erschienen gesetzt – Nachrücker: Begleitung Bea."));
  expect(apiMock.post).toHaveBeenCalledWith("/tournaments/t1/registrations/r3/checkin", { status: "no_show" });
  expect(screen.getByTestId("lead-checkin-summary")).toHaveTextContent("2 nicht erschienen");
});

test("Team-Zeile: ein Team, zehn Mitglieder ohne Aufstellung - oder Spielt/Ersatz; Suche findet Mitglieder", async () => {
  renderBoard(TEAM_BOARD);
  const lions = await screen.findByTestId("lead-checkin-row-lsw");
  expect(screen.getAllByRole("listitem")).toHaveLength(2);
  expect(lions).toHaveTextContent("[LSW]");
  const members = within(screen.getByTestId("lead-checkin-members-lsw"));
  expect(members.getByText(/Keine Aufstellung – ganzes Team · 2 von 10 sagen „Ich bin da“/)).toBeInTheDocument();
  expect(members.getByText("Mitglied 0 (Leitung)", { exact: false })).toBeInTheDocument();
  expect(members.getByText("Maximilian-Alexander von Hohenzollern-Sigmaringen")).toBeInTheDocument();
  // Finanzen sehen den Betrag am Etikett.
  expect(screen.getByTestId("lead-checkin-fee-lsw")).toHaveTextContent(/Startgeld offen · €\s50,00/);

  const falcons = within(screen.getByTestId("lead-checkin-members-flk"));
  expect(falcons.getByText("Spielt")).toBeInTheDocument();
  expect(falcons.getByText("Ersatz")).toBeInTheDocument();
  expect(counter()).toHaveTextContent("1 von 2 da");

  fireEvent.change(screen.getByTestId("lead-checkin-search"), { target: { value: "hohenzollern" } });
  expect(screen.getAllByRole("listitem").map((item) => item.dataset.testid)).toEqual(["lead-checkin-row-lsw"]);
  expect(screen.getByTestId("lead-checkin-search")).toHaveAttribute("placeholder", "Team, Kürzel oder Mitglied suchen");
});

test("„Nicht erschienen“ fragt vorher, wenn dann jemand von der Warteliste nachrückt", async () => {
  apiMock.post.mockResolvedValue({ data: { id: "r3", status: "no_show", waitlist_moved_up: [], placement: null } });
  renderBoard({ ...SOLO_BOARD, waitlist_moves_up: true });
  fireEvent.click(await screen.findByTestId("lead-checkin-noshow-r3"));
  const question = screen.getByTestId("lead-checkin-ask-r3");
  expect(question).toHaveAttribute("role", "alertdialog");
  expect(question).toHaveTextContent("Dann rückt jemand von der Warteliste nach – das lässt sich nicht einfach rückgängig machen.");
  expect(apiMock.post).not.toHaveBeenCalled();
  expect(screen.getByTestId("lead-checkin-ask-cancel-r3")).toHaveFocus();

  fireEvent.click(screen.getByTestId("lead-checkin-ask-cancel-r3"));
  expect(screen.queryByTestId("lead-checkin-ask-r3")).toBeNull();
  expect(apiMock.post).not.toHaveBeenCalled();

  fireEvent.click(screen.getByTestId("lead-checkin-noshow-r3"));
  fireEvent.keyDown(screen.getByTestId("lead-checkin-ask-r3"), { key: "Escape" });
  expect(screen.queryByTestId("lead-checkin-ask-r3")).toBeNull();

  fireEvent.click(screen.getByTestId("lead-checkin-noshow-r3"));
  fireEvent.click(screen.getByTestId("lead-checkin-ask-confirm-r3"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/tournaments/t1/registrations/r3/checkin", { status: "no_show" }));
  expect(screen.queryByTestId("lead-checkin-ask-r3")).toBeNull();
});

test("ohne Nachrücker kein Zwischenschritt", async () => {
  apiMock.post.mockResolvedValue({ data: { id: "r3", status: "no_show", waitlist_moved_up: [], placement: null } });
  renderBoard({ ...SOLO_BOARD, waitlist_moves_up: false });
  fireEvent.click(await screen.findByTestId("lead-checkin-noshow-r3"));
  expect(screen.queryByTestId("lead-checkin-ask-r3")).toBeNull();
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/tournaments/t1/registrations/r3/checkin", { status: "no_show" }));
});

test("„Freigabe offen“: kein „Da“, sondern „Erst freigeben“ mit Weg in die Verwaltung", async () => {
  renderBoard(SOLO_BOARD);
  const row = await screen.findByTestId("lead-checkin-row-r5");
  expect(within(row).queryByRole("button", { name: /ist da/ })).toBeNull();
  expect(screen.queryByTestId("lead-checkin-here-r5")).toBeNull();
  expect(row).toHaveTextContent("Freigabe offen");
  const link = screen.getByTestId("lead-checkin-approve-r5");
  expect(link).toHaveTextContent("Erst freigeben");
  expect(link.getAttribute("href")).toBe("/admin/tournaments/t1?tab=participants");
  fireEvent.click(screen.getByTestId("lead-checkin-filter-missing"));
  expect(screen.getByTestId("lead-checkin-row-r5")).toBeInTheDocument();
});

test("eine Liste von vor dem eigenen Tipp setzt die Zeile nicht zurück (veraltete Antwort)", async () => {
  renderBoard(SOLO_BOARD);
  await screen.findByTestId("lead-checkin-row-r3");
  // Ein Live-Nachladen startet - seine Antwort kommt erst nach dem Tipp an und kennt ihn nicht.
  let oldAnswer;
  apiMock.get.mockImplementationOnce(() => new Promise((resolve) => { oldAnswer = resolve; }));
  let reload;
  act(() => { reload = live.load(); });
  apiMock.post.mockResolvedValueOnce({ data: { id: "r3", status: "checked_in", checked_in_at: "2026-11-14T17:10:00+00:00" } });
  fireEvent.click(screen.getByTestId("lead-checkin-here-r3"));
  await waitFor(() => expect(screen.getByTestId("lead-checkin-row-r3")).toHaveTextContent("Da · 18:10"));
  await act(async () => {
    oldAnswer({ data: SOLO_BOARD });
    await reload;
  });
  expect(screen.getByTestId("lead-checkin-row-r3")).toHaveAttribute("data-status", "checked_in");
  expect(counter()).toHaveTextContent("2 von 5 da");
});

// Startgeld vor Ort (#2869): „Bar bezahlt“ und „Karte bezahlt“ in der Zeile, darunter die Kasse mit Summen und Abschluss.
const ONSITE_BOARD = {
  applies: true, team_mode: false, tournament: { id: "t3", slug: "lions-cup", title: "Lions Cup", self_checkin: false },
  rows: [
    solo("o1", "Emil", { fee: "onsite", fee_cents: 1500, fee_currency: "EUR" }),
    solo("o2", "Frida", { status: "checked_in", checked_in: true, fee: "paid", fee_method: "card", fee_cents: 1500, fee_currency: "EUR" }),
    solo("o3", "Gustav", { status: "pending", fee: "onsite", fee_cents: 1500, fee_currency: "EUR" }),
  ],
};
const CASH = {
  payment_mode: "onsite", today: "2027-01-31", open: [{ registration_id: "o1", name: "Emil", amount_cents: 1500, currency: "EUR", checked_in: false }],
  paid: [{ registration_id: "o2", name: "Frida", amount_cents: 1500, currency: "EUR", method: "card", paid_at: "2027-01-31T09:00:00Z", day: "2027-01-31",
    recorded_by_name: "Leitung", receipt: "waiting", invoice_ref: "", send_receipt: true, can_undo: true }],
  days: [{ day: "2027-01-31", cash_cents: 0, card_cents: 1500, total_cents: 1500, count: 1, closed: false }], closings: [],
};

test("vor Ort kassieren: Bar in der Zeile, Kasse mit Summen, Abschluss mit gezähltem Bargeld", async () => {
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url.endsWith("/lead/cash") ? CASH : ONSITE_BOARD }));
  apiMock.post.mockResolvedValue({ data: { difference_cents: 0 } });
  render(<CheckinBoard slug="lions-cup" tournamentId="t3" />);
  await screen.findByTestId("cash-desk");
  expect(screen.getByTestId("lead-checkin-summary")).toHaveTextContent("2 zahlen vor Ort");
  expect(screen.getByTestId("lead-checkin-onsite-o1")).toHaveTextContent("Zahlt vor Ort · 15,00 €");
  expect(screen.getByTestId("lead-checkin-onsite-o2")).toHaveTextContent("Bezahlt Karte · 15,00 €");
  expect(screen.queryByTestId("lead-checkin-pay-o3")).not.toBeInTheDocument();
  expect(screen.getByTestId("cash-desk-card")).toHaveTextContent("15,00 €");

  fireEvent.click(screen.getByTestId("lead-checkin-send-receipt").querySelector("input"));
  fireEvent.click(screen.getByTestId("lead-checkin-pay-cash-o1"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/tournaments/t3/lead/cash/o1", { method: "cash", amount_cents: 1500, send_receipt: false }));
  await waitFor(() => expect(screen.getByTestId("lead-checkin-onsite-o1")).toHaveTextContent("Bezahlt bar"));
  expect(screen.queryByTestId("lead-checkin-pay-o1")).not.toBeInTheDocument();

  fireEvent.click(screen.getByTestId("cash-desk-receipt-o2"));
  expect(screen.getByTestId("cash-desk-receipt")).toHaveTextContent("Quittung");
  expect(screen.getByTestId("cash-desk-receipt")).toHaveTextContent("Startgeld Lions Cup");

  fireEvent.change(screen.getByTestId("cash-desk-counted"), { target: { value: "0" } });
  expect(screen.getByTestId("cash-desk-difference")).toHaveTextContent("Kasse stimmt");
  fireEvent.click(screen.getByTestId("cash-desk-close"));
  // Erst die Rückfrage - ein Tipp allein schließt nichts ab.
  expect(apiMock.post).not.toHaveBeenCalledWith("/tournaments/t3/lead/cash-closing", expect.anything());
  expect(screen.getByTestId("cash-desk-confirm")).toHaveTextContent("geht nicht rückgängig");
  fireEvent.click(screen.getByTestId("cash-desk-confirm-close"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/tournaments/t3/lead/cash-closing", { day: "2027-01-31", counted_cash_cents: 0, note: "" }));
});

test("ohne Startgeld vor Ort keine Kasse", async () => {
  renderBoard(SOLO_BOARD);
  await screen.findByTestId("lead-checkin-list");
  expect(screen.queryByTestId("cash-desk")).not.toBeInTheDocument();
  expect(screen.queryByTestId("lead-checkin-send-receipt")).not.toBeInTheDocument();
});

test("ein vergessener Tag lässt sich nachholen - Auswahl der offenen Tage", async () => {
  const cash = { ...CASH, days: [{ day: "2027-01-30", cash_cents: 3000, card_cents: 0, total_cents: 3000, count: 2, closed: false }, ...CASH.days] };
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url.endsWith("/lead/cash") ? cash : ONSITE_BOARD }));
  apiMock.post.mockResolvedValue({ data: { difference_cents: null } });
  render(<CheckinBoard slug="lions-cup" tournamentId="t3" />);
  await screen.findByTestId("cash-desk-day");
  expect(screen.getByTestId("cash-desk-closing")).toHaveTextContent("bar 30,00 €");
  fireEvent.click(screen.getByTestId("cash-desk-close"));
  fireEvent.click(screen.getByTestId("cash-desk-confirm-close"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/tournaments/t3/lead/cash-closing", { day: "2027-01-30", counted_cash_cents: null, note: "" }));
});

test("Kassenabschluss nur für die Turnierleitung - Helfer sehen statt des Knopfs, wer abschließt", async () => {
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url.endsWith("/lead/cash") ? { ...CASH, can_close: false } : ONSITE_BOARD }));
  render(<CheckinBoard slug="lions-cup" tournamentId="t3" />);
  await screen.findByTestId("cash-desk");
  expect(screen.queryByTestId("cash-desk-close")).not.toBeInTheDocument();
  expect(screen.queryByTestId("cash-desk-counted")).not.toBeInTheDocument();
  expect(screen.getByTestId("cash-desk-close-hint")).toHaveTextContent("Turnierleitung");
});

// #2938: Bestätigen über den Check-in-Dienst belegt in einem vollen Turnier einen Platz über der Höchstzahl - erst fragen.
const FULL = { response: { status: 409, data: { detail: { code: "tournament_full", taken: 4, limit: 4, message: "Das Turnier ist voll (4 von 4 Plätzen). Trotzdem eintragen - oder auf die Warteliste setzen?" } } } };

test("Turnier voll: die Zeile fragt „Turnier ist voll“, erst „Trotzdem eintragen“ schickt allow_overbooking", async () => {
  apiMock.post.mockRejectedValueOnce(FULL).mockResolvedValueOnce({ data: { id: "r4", status: "approved", placement: null } });
  renderBoard(SOLO_BOARD);
  fireEvent.click(await screen.findByTestId("lead-checkin-undo-r4"));
  const question = await screen.findByTestId("lead-checkin-full-r4");
  expect(question).toHaveAttribute("role", "alertdialog");
  expect(question).toHaveTextContent("Turnier ist voll.");
  expect(question).toHaveTextContent("4 von 4 Plätzen");
  expect(apiMock.post).toHaveBeenCalledTimes(1);
  expect(apiMock.post.mock.calls[0]).toEqual(["/tournaments/t1/registrations/r4/checkin", { status: "approved" }]);
  expect(toast.error).not.toHaveBeenCalled();
  expect(screen.getByTestId("lead-checkin-row-r4")).toHaveAttribute("data-status", "no_show");
  expect(screen.getByTestId("lead-checkin-full-cancel-r4")).toHaveFocus();

  fireEvent.click(screen.getByTestId("lead-checkin-full-confirm-r4"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledTimes(2));
  expect(apiMock.post.mock.calls[1]).toEqual(["/tournaments/t1/registrations/r4/checkin", { status: "approved", allow_overbooking: true }]);
  await waitFor(() => expect(screen.getByTestId("lead-checkin-row-r4")).toHaveAttribute("data-status", "approved"));
  expect(screen.queryByTestId("lead-checkin-full-r4")).toBeNull();
});

test("Turnier voll: „Abbrechen“ und Escape schicken nichts weiter", async () => {
  apiMock.post.mockRejectedValue(FULL);
  renderBoard(SOLO_BOARD);
  fireEvent.click(await screen.findByTestId("lead-checkin-undo-r4"));
  await screen.findByTestId("lead-checkin-full-r4");
  fireEvent.click(screen.getByTestId("lead-checkin-full-cancel-r4"));
  expect(screen.queryByTestId("lead-checkin-full-r4")).toBeNull();

  fireEvent.click(screen.getByTestId("lead-checkin-undo-r4"));
  await screen.findByTestId("lead-checkin-full-r4");
  fireEvent.keyDown(screen.getByTestId("lead-checkin-full-r4"), { key: "Escape" });
  expect(screen.queryByTestId("lead-checkin-full-r4")).toBeNull();
  expect(apiMock.post).toHaveBeenCalledTimes(2);
  expect(apiMock.post.mock.calls.every(([, body]) => !("allow_overbooking" in body))).toBe(true);
  expect(toast.error).not.toHaveBeenCalled();
  expect(screen.getByTestId("lead-checkin-row-r4")).toHaveAttribute("data-status", "no_show");
});
