import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";

// Events an mehreren Standorten (#203) und Karte aus der Adresse (#204): ein Standort sieht aus wie
// vorher, mehrere werden als Karten mit je eigener Karte gezeigt; die Kartensuche nimmt die Adresse.

const apiMock = { get: vi.fn(), delete: vi.fn() };
const confirmMock = vi.fn(async () => true);
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (e, f) => f, resolveMediaUrl: (u) => u }));
const authState = { user: null };
vi.mock("@/context/AuthContext", () => ({ useAuth: () => authState }));
vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/components/tls/CookieConsent", () => ({ useCookieConsent: () => ({ hasConsent: () => true }) }));
vi.mock("@/hooks/useApiInvalidation", () => ({ useApiInvalidation: () => {} }));
vi.mock("@/hooks/useDocumentTitle", () => ({ useDocumentTitle: () => {} }));
vi.mock("@/hooks/useCanonicalSlugRedirect", () => { const accepts = () => true; return { useCanonicalSlugRedirect: () => {}, useRequestSlug: (slug) => slug, useSlugAlias: (slug) => ({ requestSlug: slug, aliasId: null, accepts }) }; });
vi.mock("@/components/tls/RichContent", () => ({ RichContent: () => null }));
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => confirmMock }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock("@/pages/public/EventLivePage", () => ({ EventLiveBoard: ({ event }) => <div data-testid="live-board">Live {event.name}</div> }));

const EventDetailPage = (await import("./EventDetailPage")).default;

// Die Seite rechnet „vorbei“ nach dem Wiener Tag (#1221) - die Uhr steht in diesen Tests fest.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-10-10T10:00:00Z"));
  authState.user = null;
});
afterEach(() => vi.useRealTimers());

const base = {
  id: "e1", slug: "ausflug", name: "Vereinsausflug", status: "scheduled", visibility: "public", show_map: true,
  start_date: "2026-10-31T14:00:00+00:00", location: "Treffpunkt Vereinsheim", address: "Bahnhofstraße 1", postal_code: "6410", city: "Telfs", country: "Österreich",
  map_query: "Bahnhofstraße 1, 6410 Telfs, Österreich", registrations: [], sponsors: [], albums: [], news: [], tournaments: [], f1_challenges: [],
};

function renderPage(event) {
  apiMock.get.mockResolvedValue({ data: event });
  return render(
    <MemoryRouter initialEntries={["/events/ausflug"]}>
      <Routes><Route path="/events/:slug" element={<EventDetailPage />} /></Routes>
    </MemoryRouter>,
  );
}

test("ein Standort: wie bisher - und die Karte sucht die Adresse, nicht den Namen", async () => {
  renderPage({ ...base, locations: [{ key: "ort-1", name: "Treffpunkt Vereinsheim", address_line: "Bahnhofstraße 1, 6410 Telfs, Österreich", map_query: "Bahnhofstraße 1, 6410 Telfs, Österreich" }] });
  expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Vereinsausflug");
  expect(screen.queryByTestId("event-locations")).not.toBeInTheDocument();
  expect(screen.queryByTestId("event-location-count")).not.toBeInTheDocument();
  const frame = screen.getByTitle("Karte Vereinsausflug");
  expect(frame.getAttribute("src")).toContain(encodeURIComponent("Bahnhofstraße 1, 6410 Telfs, Österreich"));
  expect(frame.getAttribute("src")).not.toContain(encodeURIComponent("Treffpunkt"));
});

// Plan A/B/C (#2613) und Abstimmungen (#2612): „Plan B aktiv“ oben, alle Pläne unter „Infos“, die Abstimmung nach
// „Dein Event“ - ohne den Ablauf der Abschnitte (wie in der App) zu ändern.
test("Ausweichort und Abstimmung: Hinweis oben, Pläne unter Infos, Abstimmung mit Frist", async () => {
  const plans = [
    { key: "plan-a", label: "Plan A", letter: "A", name: "Rodelbahn Hochegg", address_line: "Hocheggweg 1, 6410 Telfs", note: "", active: false },
    { key: "plan-b", label: "Plan B", letter: "B", name: "Rodelbahn Gaisalm", address_line: "Gaisweg 5, 6410 Telfs", note: "Bei wenig Schnee", active: true },
  ];
  renderPage({
    ...base, location: "Rodelbahn Gaisalm", address: "Gaisweg 5", country: "",
    place_plan: { ...plans[1], total: 2, alternative: true }, place_plans: plans,
    polls: [{ id: "p1", question: "Garage oder Garten?", options: [{ code: "o1", label: "Garage" }, { code: "o2", label: "Garten" }], max_choices: 1,
      status: "open", closes_at: "2026-10-20T16:00:00Z", results_visibility: "after_close", can_vote: false, rights: [], reason: "login",
      reason_text: "Abstimmen können nur Angemeldete – melde dich zuerst an.", result: null, result_hidden: true }],
  });
  const notice = await screen.findByTestId("event-place-plan-notice");
  expect(notice).toHaveTextContent("Plan B aktiv");
  expect(notice).toHaveTextContent("Rodelbahn Gaisalm · Gaisweg 5, 6410 Telfs");
  expect(notice).toHaveTextContent("Bei wenig Schnee");
  expect(screen.getByTestId("event-place-plans")).toHaveTextContent("Ort: A, B");
  expect(screen.getByTestId("event-place-plan-plan-b")).toHaveAttribute("data-active", "1");
  expect(screen.getByTestId("event-facts-where")).toHaveTextContent("Plan B aktiv · Bei wenig Schnee");
  expect(screen.getByTestId("event-poll-p1-deadline")).toHaveTextContent("Abstimmen bis Di 20. Oktober · 18:00");
  expect(screen.getByTestId("event-poll-p1-hidden")).toHaveTextContent("Das Ergebnis erscheint nach der Frist");
});

test("mehrere Standorte: Zähler im Kopf, je Standort Karte, Zeiten und Adresse", async () => {
  renderPage({ ...base, locations: [
    { key: "ort-1", name: "Treffpunkt Vereinsheim", start_date: "2026-10-31T14:00:00+00:00", door_time: "2026-10-31T13:30:00+00:00", address_line: "Bahnhofstraße 1, 6410 Telfs, Österreich", map_query: "Bahnhofstraße 1, 6410 Telfs, Österreich", max_participants: 30 },
    { key: "ort-2", name: "Kartbahn", start_date: "2026-10-31T16:00:00+00:00", end_date: "2026-10-31T19:00:00+00:00", address_line: "Innsbruck", map_query: "Innsbruck", note: "Fahrt mit dem Bus" },
  ] });
  expect(await screen.findByTestId("event-location-count")).toHaveTextContent("2 Standorte");
  const block = screen.getByTestId("event-locations");
  expect(block).toHaveTextContent("Treffpunkt Vereinsheim");
  expect(block).toHaveTextContent("Kartbahn");
  expect(block).toHaveTextContent("30 Plätze");
  expect(block).toHaveTextContent("Fahrt mit dem Bus");
  expect(screen.getByTitle("Karte Kartbahn").getAttribute("src")).toContain(encodeURIComponent("Innsbruck"));
  expect(screen.getByTitle("Karte Treffpunkt Vereinsheim")).toBeInTheDocument();
  expect(screen.queryByTitle("Karte Vereinsausflug")).not.toBeInTheDocument();
});

// Schritt-Leiste (#1081): mit Kosten sieht man, wo die eigene Anmeldung steht; ohne Kosten ist es ein Schritt.
test("Anmeldung mit Kosten: Leiste Anmeldung, Bezahlen, Dabei mit dem echten Stand", async () => {
  const offer = { enabled: true, currency: "EUR", positions: [{ key: "ticket", label: "Ticket", amount_cents: 1500, basis: "per_person", optional: false }] };
  const registered = { id: "r1", status: "registered", seat_count: 1, companion_count: 0, price: { total_cents: 1500, currency: "EUR", billing_status: "pending" } };
  const { unmount } = renderPage({ ...base, has_registration: true, offer, own_registration: registered });
  expect(await screen.findByTestId("event-register-steps")).toHaveAttribute("aria-label", "Schritt 2 von 3: Bezahlen");
  unmount();
  renderPage({ ...base, has_registration: true, offer, own_registration: { ...registered, price: { ...registered.price, billing_status: "paid" } } });
  expect(await screen.findByTestId("event-register-steps")).toHaveAttribute("aria-label", "Schritt 3 von 3: Dabei");
});

// Volles Event (#2127, EV7): der Knopf sagt, was passiert - ohne Preis; die Meldung folgt dem Stand vom Server.
describe("Anmeldung bei vollem Event", () => {
  const offer = { enabled: true, currency: "EUR", positions: [{ key: "ticket", label: "Ticket", amount_cents: 1000, basis: "per_person", optional: false }] };
  const open = {
    ...base, status: "registration_open", has_registration: true, offer, max_participants: 2, allow_companions: true, max_companions_per_registration: 2,
    public_phase: { state: "registration_open", label: "Anmeldung offen" }, registration_summary: { reserved_seats: 1, registered_count: 1 },
  };
  beforeEach(async () => {
    authState.user = { id: "u1", username: "paula" };
    apiMock.post = vi.fn();
    (await import("sonner")).toast.success.mockClear();
  });

  test("freier Platz: Preis auf dem Knopf; zu viele Begleitpersonen: Warteliste ohne Preis", async () => {
    renderPage(open);
    const submit = await screen.findByTestId("event-register-submit");
    expect(submit).toHaveTextContent("Verbindlich anmelden");
    expect(screen.getByTestId("event-quote")).toBeInTheDocument();
    expect(screen.queryByTestId("event-waitlist-note")).toBeNull();

    // Begleitpersonen mit Namen (#2615): eine Zeile mehr ist ein Platz mehr.
    // Die neue Zeile erscheint nach dem Klick erst im nächsten Durchgang - unter Last in der CI darauf warten.
    // Erst klicken, wenn der Knopf bereit ist; der Klick wird wiederholt, falls er vor dem Fertigladen ins Leere ging.
    const add = await screen.findByTestId("event-register-companions-add");
    await waitFor(() => expect(add).toBeEnabled(), { timeout: 5000 });
    await waitFor(() => {
      if (!screen.queryByTestId("event-register-companions-name-0")) fireEvent.click(add);
      expect(screen.getByTestId("event-register-companions-name-0")).toBeInTheDocument();
    }, { timeout: 5000 });
    fireEvent.change(screen.getByTestId("event-register-companions-name-0"), { target: { value: "Gast Anna" } });
    await waitFor(() => expect(submit).toHaveTextContent("Auf die Warteliste"), { timeout: 5000 });
    expect(submit).not.toHaveTextContent("€");
    expect(screen.queryByTestId("event-quote")).toBeNull();
    expect(screen.getByTestId("event-waitlist-note")).toHaveTextContent("Nur noch 1 Platz frei");
    expect(screen.getByTestId("event-waitlist-note")).toHaveTextContent("Bezahlt wird erst, wenn du nachrückst.");
  });

  test("voll: die Meldung folgt dem Stand vom Server", async () => {
    const { toast } = await import("sonner");
    apiMock.post.mockResolvedValue({ data: { status: "waitlist" } });
    renderPage({ ...open, registration_summary: { reserved_seats: 2, registered_count: 2 } });
    const submit = await screen.findByTestId("event-register-submit");
    expect(submit).toHaveTextContent("Auf die Warteliste");
    fireEvent.click(submit);
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Du stehst auf der Warteliste. Wird ein Platz frei, bekommst du Bescheid."));
  });

  test("Platz frei: „Du bist angemeldet.“", async () => {
    const { toast } = await import("sonner");
    apiMock.post.mockResolvedValue({ data: { status: "registered" } });
    renderPage(open);
    fireEvent.click(await screen.findByTestId("event-register-submit"));
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Du bist angemeldet."));
  });
});

// Externer Anmeldelink (#2127, EV11): Plätze und Leitungsseite führt die andere Seite.
test("externer Anmeldelink: keine Zahlen, kein Link zur Leitungsseite", async () => {
  renderPage({ ...base, has_registration: true, registration_url: "https://example.test/tickets", max_participants: 40, can_check_in: true, registration_summary: { reserved_seats: 0, spots_left: 40 }, public_phase: { state: "registration_open", label: "Anmeldung offen" } });
  const panel = await screen.findByTestId("event-yours");
  expect(panel).toHaveTextContent("Registrierung möglich");
  expect(screen.queryByTestId("event-registration-stats")).toBeNull();
  expect(panel).not.toHaveTextContent("Freie Plätze");
  expect(screen.queryByTestId("event-participants-summary")).toBeNull();
  expect(screen.queryByTestId("event-lead-link")).toBeNull();
});

// Die Liste der Anmeldungen (#2127, EV10): Warteliste getrennt, Stornierte nicht, nach 12 Namen „+N weitere“.
test("Teilnehmerliste: Warteliste getrennt, keine Stornierten, „+N weitere“ zeigt alle", async () => {
  const people = Array.from({ length: 14 }, (_, index) => ({ id: `p${index}`, display_name: `Person ${index}`, status: "registered", seat_count: 1 }));
  renderPage({
    ...base, has_registration: true,
    registrations: [...people, { id: "s1", display_name: "Otto Storno", status: "cancelled", seat_count: 1 }, { id: "n1", display_name: "Nele Nicht", status: "no_show", seat_count: 1 }],
    waitlist_registrations: [{ id: "w1", display_name: "Ella Wartend", status: "waitlist", seat_count: 2 }],
  });
  const list = await screen.findByTestId("event-participants");
  expect(list).toHaveTextContent("Person 11");
  expect(list).not.toHaveTextContent("Person 12");
  expect(list).not.toHaveTextContent("Otto Storno");
  expect(list).not.toHaveTextContent("Nele Nicht");
  expect(list).not.toHaveTextContent("Ella Wartend");
  expect(screen.getByTestId("event-waitlist")).toHaveTextContent("Ella Wartend");
  // Gesichter (#2676): die Plätze stehen als „+1 Begleitung“ unter dem Namen.
  expect(screen.getByTestId("event-participant-plus-w1")).toHaveTextContent("+1 Begleitung");

  expect(screen.getByTestId("event-participants-more")).toHaveTextContent("+2 weitere");
  // Vor dem Aufdecken trägt keine Kachel die Bewegung - danach nur die zwei neuen, gestaffelt.
  expect(document.querySelectorAll(".tls-participant--revealed")).toHaveLength(0);
  fireEvent.click(screen.getByTestId("event-participants-more"));
  expect(list).toHaveTextContent("Person 13");
  expect(screen.queryByTestId("event-participants-more")).toBeNull();
  expect(screen.getByTestId("event-participant-p12")).toHaveClass("tls-participant--revealed");
  expect(screen.getByTestId("event-participant-p13").style.getPropertyValue("--tls-reveal-step")).toBe("1");
  expect(screen.getByTestId("event-participant-p11")).not.toHaveClass("tls-participant--revealed");
  // Der Knopf ist weg - der Fokus springt auf die erste neu sichtbare Kachel, nicht an den Anfang der Seite.
  await waitFor(() => expect(document.activeElement).toBe(screen.getByTestId("event-participant-p12")));
  expect(screen.getByTestId("event-participant-p12")).toHaveAttribute("tabindex", "-1");
});

// Teilnehmer als Gesichter (#2676): Raster mit Bild und Name, Kopfzeile mit Plätzen samt Begleitung, „Du“ an der eigenen
// Kachel; beim Einlass „11 da · 1 fehlt noch“, Häkchen statt Schild und „Fehlt noch“ nur bei dem, der fehlt.
describe("Teilnehmer als Gesichter", () => {
  const faces = [
    { id: "a", user_id: "u-a", display_name: "Probe Anna", status: "registered", seat_count: 3, companion_count: 2, avatar_url: "/uploads/probe-a.webp" },
    { id: "b", user_id: "u-b", display_name: "Probe Bernd", status: "registered", seat_count: 1, companion_count: 0, avatar_url: null },
    { id: "c", user_id: "u-self", display_name: "Probe Ich", status: "registered", seat_count: 1, companion_count: 0, avatar_url: null },
  ];

  test("vor dem Einlass: „5 angemeldet · 15 Plätze frei“, Bild nur, wo der Server eines schickt", async () => {
    authState.user = { id: "u-self", username: "probe-ich" };
    renderPage({
      ...base, has_registration: true, max_participants: 20, registrations: faces,
      public_phase: { state: "registration_open", label: "Anmeldung offen" },
      registration_summary: { reserved_seats: 5, registered_count: 3, companion_count: 2, spots_left: 15, checked_in_seats: 0 },
    });
    const summary = await screen.findByTestId("event-participants-summary");
    expect(summary).toHaveAttribute("data-phase", "before");
    expect(summary).toHaveTextContent("3 Anmeldungen, 5 Plätze belegt, 15 frei");
    expect(screen.getByTestId("event-participants-bar").style.transform).toBe("scaleX(0.25)");
    expect(screen.getByTestId("event-participant-a").querySelector(".tls-participant__face img")).not.toBeNull();
    expect(screen.getByTestId("event-participant-b").querySelector(".tls-participant__face")).toHaveTextContent("PB");
    expect(screen.getByTestId("event-participant-plus-a")).toHaveTextContent("+2 Begleitung");
    expect(screen.queryByTestId("event-participant-plus-b")).toBeNull();
    expect(screen.getByTestId("event-participant-c")).toHaveClass("tls-you");
    expect(screen.getByTestId("event-participant-me-c")).toHaveTextContent(/^Du$/);
    // Der Normalfall trägt kein Schild.
    expect(document.querySelectorAll("[data-testid='event-participants'] .tls-status-chip")).toHaveLength(0);
  });

  test("beim Einlass: „4 da · 1 fehlt noch“, Häkchen am Bild, „Fehlt noch“ nur bei dem, der fehlt", async () => {
    renderPage({
      ...base, status: "live", has_registration: true, max_participants: 20,
      registrations: faces.map((row) => (row.id === "b" ? row : { ...row, status: "checked_in" })),
      public_phase: { state: "live", label: "Läuft" },
      registration_summary: { admission_active: true, reserved_seats: 5, registered_count: 3, checked_in_count: 2, checked_in_seats: 4, spots_left: 15 },
    });
    const summary = await screen.findByTestId("event-participants-summary");
    expect(summary).toHaveAttribute("data-phase", "checkin");
    expect(summary).toHaveTextContent("4 von 5 Personen da, 1 fehlt noch");
    expect(screen.getByTestId("event-count-missing")).toHaveClass("text-warn");
    expect(screen.getByTestId("participant-check-a")).toBeInTheDocument();
    expect(screen.queryByTestId("participant-check-b")).toBeNull();
    expect(screen.getByTestId("participant-missing-b")).toHaveTextContent("Fehlt noch");
    expect(document.querySelectorAll("[data-testid='event-participants'] .tls-status-chip")).toHaveLength(1);
  });

  test("läuft, aber ohne Einlass (Server: admission_active falsch): kein „0 da“, kein Schild", async () => {
    renderPage({
      ...base, status: "live", has_registration: true, max_participants: 20, registrations: faces,
      public_phase: { state: "live", label: "Läuft" },
      registration_summary: { admission_active: false, reserved_seats: 5, registered_count: 3, checked_in_count: 0, checked_in_seats: 0, spots_left: 15 },
    });
    const summary = await screen.findByTestId("event-participants-summary");
    expect(summary).toHaveAttribute("data-phase", "before");
    expect(summary).toHaveTextContent("3 Anmeldungen, 5 Plätze belegt, 15 frei");
    expect(document.querySelectorAll("[data-testid='event-participants'] .tls-status-chip")).toHaveLength(0);
  });

  // Jede Zahl nur an einer Stelle: Anmeldungen, belegte und freie Plätze und die Warteliste stehen nur noch in der Kopfzeile -
  // keine Kacheln „Reserviert/Anmeldungen/Begleitp.“, kein „Freie Plätze: …“. Ohne öffentliche Liste bleibt die Kopfzeile.
  test("Zahlen nur in der Kopfzeile - auch ohne öffentliche Liste", async () => {
    renderPage({
      ...base, has_registration: true, max_participants: 30, registrations: [], participant_view: "none",
      public_phase: { state: "registration_open", label: "Anmeldung offen" },
      registration_summary: { registered_count: 6, reserved_seats: 8, companion_count: 2, spots_left: 22, waitlist_count: 1 },
    });
    const panel = await screen.findByTestId("event-yours");
    expect(screen.getByTestId("event-participants-summary")).toHaveTextContent("6 Anmeldungen, 8 Plätze belegt, 22 frei, 1 auf der Warteliste");
    expect(screen.queryByTestId("event-registration-stats")).toBeNull();
    expect(panel).not.toHaveTextContent("Freie Plätze");
    expect(panel).not.toHaveTextContent("Reserviert");
    // Sichtbar genau einmal (der Satz für Vorleseprogramme steht zusätzlich unsichtbar daneben).
    const visible = panel.cloneNode(true);
    visible.querySelectorAll(".sr-only").forEach((node) => node.remove());
    expect(visible.textContent.match(/Plätze belegt/g)).toHaveLength(1);
    expect(visible.textContent.match(/Warteliste/g)).toHaveLength(1);
    expect(screen.queryByTestId("event-participants-list")).toBeNull();
  });

  test("Warteliste: Raster ohne Kopfzeile und ohne Schild", async () => {
    renderPage({
      ...base, has_registration: true, registrations: [faces[0]],
      waitlist_registrations: [{ id: "w1", user_id: "u-w", display_name: "Probe Wartend", status: "waitlist", seat_count: 1, avatar_url: null }],
      registration_summary: { reserved_seats: 3, spots_left: 0 }, max_participants: 3,
    });
    const waitlist = await screen.findByTestId("event-waitlist");
    expect(waitlist).toHaveTextContent("Probe Wartend");
    expect(waitlist.querySelector("[data-testid='event-participants-summary']")).toBeNull();
    expect(waitlist.querySelector(".tls-status-chip")).toBeNull();
    expect(screen.getByTestId("event-count-free")).toHaveTextContent("voll");
  });
});

// Aus der News (#1266): „Anmelden“ führt mit ?anmelden=1 hierher und öffnet das Formular.
test("?anmelden=1: das Anmeldeformular bekommt den Fokus, ohne den Knopf zu suchen", async () => {
  authState.user = { id: "u1", username: "paula" };
  const event = { ...base, status: "registration_open", has_registration: true, public_phase: { state: "registration_open", label: "Anmeldung offen" } };
  apiMock.get.mockResolvedValue({ data: event });
  render(
    <MemoryRouter initialEntries={["/events/ausflug?anmelden=1"]}>
      <Routes><Route path="/events/:slug" element={<EventDetailPage />} /></Routes>
    </MemoryRouter>,
  );
  const form = await screen.findByTestId("event-register-form");
  await waitFor(() => expect(form.contains(document.activeElement)).toBe(true));
});

test("Anmeldung ohne Kosten: keine Leiste", async () => {
  renderPage({ ...base, has_registration: true, own_registration: { id: "r1", status: "registered", seat_count: 1 } });
  expect(await screen.findByTestId("event-own-status")).toHaveTextContent("Du bist dabei");
  expect(screen.queryByTestId("event-register-steps")).not.toBeInTheDocument();
});

test("Partner II (#469): das Event nennt seine Partner mit Link auf die Partnerseite", async () => {
  renderPage({ ...base, partners: [{ id: "p1", slug: "pineapps-esports", name: "PineApps eSports", logo_url: "" }] });
  expect(await screen.findByTestId("event-partners")).toHaveTextContent("Gemeinsam mit");
  expect(screen.getByTestId("event-partner-pineapps-esports")).toHaveAttribute("href", "/partners/pineapps-esports");
});

test("Mehrtägig (#884): Zeitraum und Jetzt-Satz im Kopf, je Tag eine Karte, Turnier nennt seinen Tag, Kalender je Tag", async () => {
  const day = (index, patch) => ({ index, start: "10:00", end: "22:00", door: null, title: null, location_name: null, ends_next_day: false, state: "upcoming", ...patch });
  const schedule = {
    multi_day: true, count: 3, label: "3 Tage · Fr 16.10. – So 18.10.", range_label: "Fr 16.10. – So 18.10.", next_at: null,
    days: [
      day(1, { date: "2026-10-16", label: "Fr 16.10.", time_label: "18:00–23:00", start: "18:00", end: "23:00", door: "17:00", title: "Warm-up", start_at: "2026-10-16T16:00:00+00:00", end_at: "2026-10-16T21:00:00+00:00", state: "past" }),
      day(2, { date: "2026-10-17", label: "Sa 17.10.", time_label: "10:00–22:00", location_name: "Vereinsheim", start_at: "2026-10-17T08:00:00+00:00", end_at: "2026-10-17T20:00:00+00:00", state: "running" }),
      day(3, { date: "2026-10-18", label: "So 18.10.", time_label: "10:00–16:00", end: "16:00", title: "Finaltag", start_at: "2026-10-18T08:00:00+00:00", end_at: "2026-10-18T14:00:00+00:00" }),
    ],
    now: { state: "running", day_index: 2, text: "Heute 10:00–22:00" },
  };
  renderPage({
    ...base, status: "live", start_date: "2026-10-16T16:00:00+00:00", end_date: "2026-10-18T14:00:00+00:00", schedule,
    public_phase: { state: "live", label: "Tag 2/3 läuft", target_at: null, countdown_kind: null },
    tournaments: [{ id: "t1", slug: "cup", title: "Samstags-Cup", status: "scheduled", start_date: "2026-10-17T10:00:00+00:00", event_day: { index: 2, count: 3, label: "Sa 17.10.", date: "2026-10-17" } }],
  });
  expect(await screen.findByTestId("event-days-summary")).toHaveTextContent("3 Tage · Fr 16.10. – So 18.10. · Heute 10:00–22:00");
  expect(screen.getByTestId("event-days")).toHaveTextContent("Die Tage");
  expect(screen.getByTestId("event-day-1")).toHaveAttribute("data-state", "past");
  expect(screen.getByTestId("event-day-1")).toHaveTextContent("Einlass 17:00");
  expect(screen.getByTestId("event-day-1")).toHaveTextContent("Warm-up");
  expect(screen.getByTestId("event-day-2")).toHaveTextContent("Läuft");
  expect(screen.getByTestId("event-day-2")).toHaveTextContent("Vereinsheim");
  expect(screen.getByTestId("event-day-3")).toHaveTextContent("Finaltag");
  expect(screen.getByTestId("embed-event-day")).toHaveTextContent("Tag 2");

  // Kalender (#1272): ein Knopf; im Menü die Datei mit allen Tagen, je Tag Google und Outlook mit „Tag n/3“.
  fireEvent.click(screen.getByTestId("add-to-calendar-button"));
  expect(screen.getByTestId("add-to-calendar-ics")).toHaveTextContent("allen 3 Tagen");
  expect(screen.getByTestId("add-to-calendar-ics").getAttribute("href")).toBe("/api/calendar/events/ausflug.ics");
  fireEvent.click(screen.getByTestId("add-to-calendar-scope-3"));
  const google = decodeURIComponent(screen.getByTestId("add-to-calendar-google").getAttribute("href").replace(/\+/g, " "));
  expect(google).toContain("Vereinsausflug – Tag 3/3 · Finaltag");
  expect(google).toContain("20261018T080000Z/20261018T140000Z");
});

// Nach dem Ende (#1221): kein Kalender, kein „Live verfolgen“, kein „Display“ - stattdessen der Satz mit den Turnieren.
// „Display“ sehen auch vorher nur Konten mit dem Bereich Turniere.
const SUMMER = {
  ...base, slug: "ausflug", status: "scheduled", start_date: "2026-06-20T08:00:00Z", end_date: "2026-06-21T18:00:00Z",
  tournaments: [{ id: "t9", slug: "sommer-cup", title: "Sommer-Cup", status: "results_published", format: "league" }],
};

test("beendetes Event: Satz mit den Turnieren, kein Kalender, kein Live, kein Display", async () => {
  authState.user = { id: "u9", role: "club_admin", areas: ["tournaments"] };
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/events/ausflug") return { data: SUMMER };
    if (url === "/tournaments/t9/standings") return { data: [] };
    throw new Error(url);
  });
  render(
    <MemoryRouter initialEntries={["/events/ausflug"]}>
      <Routes><Route path="/events/:slug" element={<EventDetailPage />} /></Routes>
    </MemoryRouter>,
  );
  const over = await screen.findByTestId("event-over");
  expect(over).toHaveTextContent("Das Event ist vorbei – die Ergebnisse stehen bei den Turnieren:");
  expect(over.querySelector("a")).toHaveAttribute("href", "/tournaments/sommer-cup");
  expect(screen.queryByTestId("add-to-calendar-button")).toBeNull();
  expect(screen.queryByTestId("event-live-links")).toBeNull();
  expect(screen.queryByText("Live verfolgen")).toBeNull();
  expect(screen.queryByTestId("event-display-link")).toBeNull();
});

test("laufendes Event: Gäste sehen „Live verfolgen“ ohne „Display“, die Turnierleitung beides", async () => {
  const running = { ...SUMMER, start_date: "2026-10-10T08:00:00Z", end_date: "2026-10-11T18:00:00Z", tournaments: [{ ...SUMMER.tournaments[0], status: "live" }] };
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/events/ausflug") return { data: running };
    return { data: [] };
  });
  const { unmount } = render(
    <MemoryRouter initialEntries={["/events/ausflug"]}>
      <Routes><Route path="/events/:slug" element={<EventDetailPage />} /></Routes>
    </MemoryRouter>,
  );
  expect(await screen.findByTestId("event-live-links")).toHaveTextContent("Live verfolgen");
  expect(screen.queryByTestId("event-display-link")).toBeNull();
  expect(screen.queryByTestId("event-over")).toBeNull();
  expect(screen.getByTestId("add-to-calendar-button")).toBeInTheDocument();
  unmount();

  authState.user = { id: "u9", role: "tournament_admin", areas: ["tournaments", "moderation"] };
  render(
    <MemoryRouter initialEntries={["/events/ausflug"]}>
      <Routes><Route path="/events/:slug" element={<EventDetailPage />} /></Routes>
    </MemoryRouter>,
  );
  expect(await screen.findByTestId("event-display-link")).toHaveAttribute("href", "/display/event/e1");
});

// Eigene Event-Anmeldung (#1223): „Du bist dabei“ mit Plätzen in Einzahl und Mehrzahl; „Stornieren“ ist ein leiser Link
// mit Rückfrage - nur, solange der Server es erlaubt (bis zum Beginn, nicht nach dem Check-in).
function renderOwn(own) {
  return renderPage({ ...base, has_registration: true, own_registration: { id: "r1", ...own } });
}

test("vor dem Beginn: Stornieren als Link mit Rückfrage", async () => {
  apiMock.delete.mockResolvedValue({ data: { ok: true } });
  renderOwn({ status: "registered", seat_count: 1, companion_count: 0, can_cancel: true });
  expect(await screen.findByTestId("event-own-seats")).toHaveTextContent("1 Platz reserviert.");
  const link = screen.getByTestId("event-cancel-link");
  expect(link.className).not.toContain("tls-btn");
  fireEvent.click(link);
  await waitFor(() => expect(apiMock.delete).toHaveBeenCalledWith("/events/e1/registrations/me"));
  expect(confirmMock).toHaveBeenCalledWith(expect.objectContaining({ title: "Event-Anmeldung stornieren?", confirmLabel: "Stornieren" }));
});

test("Rückfrage abgelehnt: nichts wird storniert", async () => {
  confirmMock.mockResolvedValueOnce(false);
  apiMock.delete.mockClear();
  renderOwn({ status: "registered", seat_count: 2, companion_count: 1, can_cancel: true });
  fireEvent.click(await screen.findByTestId("event-cancel-link"));
  await waitFor(() => expect(confirmMock).toHaveBeenCalled());
  expect(apiMock.delete).not.toHaveBeenCalled();
  expect(screen.getByTestId("event-own-seats")).toHaveTextContent("2 Plätze reserviert, davon 1 Begleitperson.");
});

test("nach dem Beginn oder dem Check-in: kein Storno-Weg, der Kasten sagt „Du bist dabei“", async () => {
  const { unmount } = renderOwn({ status: "registered", seat_count: 3, companion_count: 2, can_cancel: false });
  expect(await screen.findByTestId("event-own-status")).toHaveTextContent("Du bist dabei");
  expect(screen.getByTestId("event-own-seats")).toHaveTextContent("3 Plätze reserviert, davon 2 Begleitpersonen.");
  expect(screen.queryByTestId("event-cancel-link")).toBeNull();
  expect(screen.queryByText("Stornieren")).toBeNull();
  unmount();
  renderOwn({ status: "checked_in", seat_count: 2, companion_count: 1, can_cancel: false });
  expect(await screen.findByTestId("event-own-status")).toHaveTextContent("Du bist dabei");
  expect(screen.getByTestId("event-own-seats")).toHaveTextContent("Eingecheckt · 2 Plätze, davon 1 Begleitperson.");
  expect(screen.queryByTestId("event-cancel-link")).toBeNull();
});

test("Warteliste: Satz in der Mehrzahl, zurückziehen vor dem Beginn möglich", async () => {
  renderOwn({ status: "waitlist", seat_count: 3, companion_count: 2, can_cancel: true });
  expect(await screen.findByTestId("event-own-status")).toHaveTextContent("Warteliste");
  expect(screen.getByTestId("event-own-seats")).toHaveTextContent("Du stehst mit 3 Plätzen auf der Warteliste, davon 2 Begleitpersonen.");
  expect(screen.getByTestId("event-cancel-link")).toBeInTheDocument();
  expect(screen.queryByText(/Platz\/Plätze|Person\(en\)|davon 0/)).toBeNull();
});

// Leere Alben (#1224): statt einer leeren Karte „Fotos folgen in den nächsten Tagen“ - nur bis 14 Tage nach dem Event;
// ohne Album steht gar nichts. Die Uhr steht fest (10.10.2026).
test("leeres Album: der Satz bis 14 Tage nach dem Event, danach und ohne Album nichts", async () => {
  const past = { ...base, status: "scheduled", start_date: "2026-10-03T08:00:00Z", end_date: "2026-10-04T18:00:00Z", albums: [], photos_coming: true };
  const { unmount } = renderPage(past);
  expect(await screen.findByTestId("event-photos-coming")).toHaveTextContent("Fotos folgen in den nächsten Tagen.");
  unmount();

  const { unmount: unmountOld } = renderPage({ ...past, start_date: "2026-09-10T08:00:00Z", end_date: "2026-09-11T18:00:00Z" });
  expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Vereinsausflug");
  expect(screen.queryByTestId("event-photos-coming")).toBeNull();
  expect(screen.queryByTestId("event-gallery")).toBeNull();
  unmountOld();

  renderPage({ ...past, photos_coming: false });
  expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Vereinsausflug");
  expect(screen.queryByTestId("event-gallery")).toBeNull();
});

test("Verwaltung: ein leeres Album steht mit Hinweis da", async () => {
  renderPage({ ...base, status: "scheduled", start_date: "2026-10-03T08:00:00Z", end_date: "2026-10-04T18:00:00Z", photos_coming: true,
    albums: [{ id: "a1", slug: "ausflug-fotos", title: "Ausflug-Fotos", is_empty: true }] });
  expect(await screen.findByTestId("event-album-empty-a1")).toHaveTextContent("leer – für Besucher unsichtbar");
  expect(screen.getByTestId("event-photos-coming")).toBeInTheDocument();
});


// Event-Seite als Startpunkt (#1183), Kopf mit Bild (#1273), Fakten-Kasten (#1346).
const LAN = {
  ...base, name: "Herbst-LAN 2026", slug: "ausflug", status: "registration_open", has_registration: true,
  public_phase: { state: "registration_open", label: "Anmeldung offen" }, start_date: "2026-10-24T16:00:00Z", end_date: "2026-10-24T21:00:00Z",
  description: "## 🎮 Herbst-LAN 2026\nDrei Stunden zocken.\n## 🚀 Noch mehr Highlights\nAlles da.",
  bring_along: ["eigener Controller", "Kopfhörer"], highlights: [{ icon: "monitor", text: "Switch-Stationen" }, { icon: "vr", text: "VR-Ecke" }],
  banner: { url: "/api/static/uploads/logo.png", kind: "logo", focus_x: 50, focus_y: 50 },
  news: [{ id: "n1", slug: "plan", title: "Der Plan", created_at: "2026-10-01T10:00:00Z" }],
  tournaments: [
    { id: "t1", slug: "mk", title: "Mario Kart", team_mode: "solo", start_date: "2026-10-24T17:00:00Z", status: "registration_open", public_phase: { state: "registration_open", label: "Anmeldung offen" } },
    { id: "t2", slug: "rl", title: "Rocket League 2v2", team_mode: "team", start_date: "2026-10-24T18:00:00Z", status: "registration_open", public_phase: { state: "registration_open" },
      my_status: { state: "approved", label: "Du bist dabei", team_name: "Lions Rocket" } },
  ],
  f1_challenges: [{ id: "f1", slug: "spa", title: "Fast Lap Spa", status: "live", public_phase: { state: "live", label: "Läuft" } }],
  sponsors: [{ id: "s1", name: "Sponsor", logo_url: "/s.png" }],
};

test("Reihenfolge wie in der App; Fakten-Kasten mit Wann, Wo, Eintritt, Mitbringen und den Knöpfen", async () => {
  authState.user = { id: "u1", role: "player", areas: [] };
  renderPage(LAN);
  expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Herbst-LAN 2026");
  const order = [...document.querySelectorAll("[data-section]")].map((node) => node.getAttribute("data-section"));
  expect(order).toEqual(["yours", "whatson", "live", "news", "infos", "sponsors"]);
  expect(screen.getByTestId("event-facts-when")).toHaveTextContent("Sa 24. Oktober · 18:00 – 23:00");
  expect(screen.getByTestId("event-facts-where")).toHaveTextContent("Treffpunkt Vereinsheim");
  expect(screen.getByTestId("event-facts-route")).toHaveAttribute("href", expect.stringContaining("google.com/maps/dir/"));
  expect(screen.getByTestId("event-facts-entry")).toHaveTextContent("frei");
  expect(screen.getByTestId("event-facts-bring")).toHaveTextContent("eigener ControllerKopfhörer");
  expect(screen.getByTestId("event-facts-register")).toHaveTextContent("Anmelden");
  expect(screen.getByTestId("event-facts")).toContainElement(screen.getByTestId("add-to-calendar-button"));
});

test("Kopf: Logo klein auf der Fläche, die Beschreibung erst unter Infos, Highlights als Kacheln ohne Emoji-Zwischentitel", async () => {
  renderPage(LAN);
  const banner = await screen.findByTestId("event-banner");
  expect(banner).toHaveAttribute("data-kind", "logo");
  expect(screen.getByTestId("event-header")).not.toHaveTextContent("Drei Stunden zocken");
  expect(screen.getByTestId("event-kind")).toHaveTextContent("Event");
  expect(screen.getByTestId("event-highlights")).toHaveTextContent("Switch-StationenVR-Ecke");
  const description = screen.getByTestId("event-description");
  expect(description).toHaveTextContent("Noch mehr Highlights");
  expect(description.textContent).not.toMatch(/🚀|🎮/);
});

test("Kopf: ein Foto füllt das Banner mit Fokuspunkt; ohne Bild ein ruhiges Zeichen", async () => {
  const { unmount } = renderPage({ ...LAN, banner: { url: "/api/static/uploads/foto.jpg", kind: "photo", focus_x: 30, focus_y: 70 } });
  const banner = await screen.findByTestId("event-banner");
  expect(banner).toHaveAttribute("data-kind", "photo");
  expect(banner.querySelector("img").style.objectPosition).toBe("30% 70%");
  unmount();
  renderPage({ ...LAN, banner: null, banner_url: null });
  expect(await screen.findByTestId("event-banner")).toHaveAttribute("data-kind", "none");
});

test("Was läuft: Zeilen mit Uhrzeit, Spielart und eigenem Stand - „Anmelden“ nur, wo man noch nicht dabei ist", async () => {
  renderPage(LAN);
  const solo = await screen.findByTestId("event-row-tournament-t1");
  expect(solo).toHaveTextContent("19:00");
  expect(solo).toHaveTextContent("Einzel");
  expect(solo.querySelector("[data-testid='event-row-register']")).not.toBeNull();
  const team = screen.getByTestId("event-row-tournament-t2");
  expect(team).toHaveTextContent("Team");
  // Zustands-Schild (#1306): das Wort im Schild, das Team daneben.
  expect(team.querySelector("[data-testid='event-row-mine']")).toHaveTextContent(/^Du bist dabei$/);
  expect(team.querySelector("[data-testid='event-row-mine-team']")).toHaveTextContent("mit Lions Rocket");
  expect(team.querySelector("[data-testid='event-row-register']")).toBeNull();
  expect(screen.getByTestId("event-row-fastlap-f1")).toHaveTextContent("Bestzeit fahren");
  expect(team.querySelector("a")).toHaveAttribute("href", "/tournaments/rl");
});

test("Gäste: „Zum Teilnehmen anmelden“; angemeldet: der eigene Stand statt „Anmelden“", async () => {
  const { unmount } = renderPage(LAN);
  expect(await screen.findByTestId("event-facts-register")).toHaveTextContent("Zum Teilnehmen anmelden");
  unmount();
  authState.user = { id: "u1", role: "player", areas: [] };
  renderPage({ ...LAN, own_registration: { id: "r1", status: "registered", seat_count: 1 } });
  expect(await screen.findByTestId("event-facts-own")).toHaveTextContent("Du bist dabei");
  expect(screen.queryByTestId("event-facts-register")).toBeNull();
  expect(screen.getByTestId("event-yours")).toHaveTextContent("Dein Event");
});

test("Reiter „Live“: aus „Live verfolgen“ und über ?tab=live; nach dem Ende gibt es ihn nicht", async () => {
  const { unmount } = renderPage(LAN);
  fireEvent.click(await screen.findByTestId("event-live-follow"));
  expect(await screen.findByTestId("live-board")).toHaveTextContent("Live Herbst-LAN 2026");
  expect(screen.getByTestId("event-tab-live")).toHaveAttribute("aria-selected", "true");
  fireEvent.click(screen.getByTestId("event-tab-overview"));
  expect(await screen.findByTestId("event-overview")).toBeInTheDocument();
  unmount();
  apiMock.get.mockResolvedValue({ data: { ...LAN, start_date: "2026-06-20T08:00:00Z", end_date: "2026-06-21T18:00:00Z" } });
  render(
    <MemoryRouter initialEntries={["/events/ausflug?tab=live"]}>
      <Routes><Route path="/events/:slug" element={<EventDetailPage />} /></Routes>
    </MemoryRouter>,
  );
  expect(await screen.findByTestId("event-over")).toBeInTheDocument();
  expect(screen.queryByTestId("event-tabs")).toBeNull();
  expect(screen.queryByTestId("live-board")).toBeNull();
});

test("Ecken-Klammern (#1316): deine Karte unter „Was läuft“ trägt Ecken und „Du“ - nie zweimal „Du“", async () => {
  const first = renderPage(LAN);
  const team = await screen.findByTestId("event-row-tournament-t2");
  expect(team.querySelector("a")).toHaveClass("tls-card", "tls-you");
  // „Du bist dabei“ sagt schon „Du“ - kein zweites Etikett.
  expect(team.querySelector("[data-testid='event-row-you']")).toBeNull();
  expect(screen.getByTestId("event-row-tournament-t1").querySelector("a")).not.toHaveClass("tls-you");
  expect(screen.getByTestId("event-row-fastlap-f1").querySelector("a")).not.toHaveClass("tls-you");
  first.unmount();

  renderPage({ ...LAN, tournaments: LAN.tournaments.map((row) => (row.id === "t2" ? { ...row, my_status: { state: "approved", label: "Angemeldet" } } : row)) });
  const again = await screen.findByTestId("event-row-tournament-t2");
  expect(again.querySelector("[data-testid='event-row-you']")).toHaveTextContent(/^Du$/);
  expect(document.querySelectorAll("[data-testid='event-row-you']")).toHaveLength(1);
});

// Unter-Events (#2663): Der Kasten „Dazu gehört“ steht nach dem Ablauf, nur mit dem, was der Server schickt; am Unter-Event
// führt „Teil von …“ zurück. Ohne beides sieht die Seite aus wie vorher.
test("Haupt-Event mit Unter-Event: Kasten „Dazu gehört“, ohne Unter-Events kein Kasten", async () => {
  const sub = { id: "e2", slug: "aussteller-lan", name: "Aussteller-LAN", visibility: "members", start_date: "2026-11-01T17:00:00+00:00", location: "Hallenkeller" };
  const first = renderPage({ ...base, sub_events: [sub] });
  const box = await screen.findByTestId("event-sub-events");
  expect(box).toHaveTextContent("Dazu gehört");
  expect(box).toHaveTextContent("Aussteller-LAN");
  expect(box).toHaveTextContent("Nur Vereinsmitglieder");
  expect(screen.queryByTestId("event-part-of")).toBeNull();
  first.unmount();

  renderPage(base);
  expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Vereinsausflug");
  expect(screen.queryByTestId("event-sub-events")).toBeNull();
  expect(screen.queryByTestId("event-part-of")).toBeNull();
});

test("Unter-Event: Rückverweis „Teil von“ auf das Haupt-Event", async () => {
  renderPage({ ...base, parent_event: { id: "e0", slug: "fruehjahrsmesse", name: "Tiroler Frühjahrsmesse" } });
  const back = await screen.findByTestId("event-part-of");
  expect(back).toHaveTextContent("Teil von Tiroler Frühjahrsmesse");
  expect(screen.getByTestId("event-part-of-link")).toHaveAttribute("href", "/events/fruehjahrsmesse");
});
// Events anderer Veranstalter (#1689): Eintritt aus seiner Angabe, Knopf zum Ticketshop in neuem Tab; Altdaten „noch nicht bekannt“.
test("fremder Veranstalter: Preis, Zusatz und „Tickets kaufen“ öffnet den Shop extern", async () => {
  renderPage({ ...base, owned_by_club: false, organizer_name: "Messe GmbH",
    external_entry: { mode: "paid", price: "ab 12 €", ticket_url: "https://tickets.example.org/messe", note: null } });
  expect(await screen.findByTestId("event-facts-entry")).toHaveTextContent("ab 12 €Tickets beim Veranstalter");
  const ticket = screen.getByTestId("event-facts-tickets");
  expect(ticket).toHaveAttribute("href", "https://tickets.example.org/messe");
  expect(ticket).toHaveAttribute("target", "_blank");
  expect(ticket).toHaveAttribute("rel", "noopener noreferrer");
  expect(ticket).toHaveTextContent("Tickets kaufen");
});

test("fremder Veranstalter ohne Angabe: „noch nicht bekannt“ statt „frei“, kein Ticket-Knopf", async () => {
  renderPage({ ...base, owned_by_club: false });
  expect(await screen.findByTestId("event-facts-entry")).toHaveTextContent("noch nicht bekannt");
  expect(screen.getByTestId("event-facts-entry")).not.toHaveTextContent("frei");
  expect(screen.queryByTestId("event-facts-tickets")).toBeNull();
});
