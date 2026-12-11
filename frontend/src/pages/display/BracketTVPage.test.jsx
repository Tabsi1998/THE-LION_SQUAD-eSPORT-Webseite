import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { runAtTestClock } from "@/testClock";

// Feste Uhr (#1307): die Datums-Texte lassen das laufende Jahr weg und sagen „heute“/„morgen“.
runAtTestClock();

// Turnierbaum-TV (#1110, #1113, #1115): der Anzeige-Schlüssel geht mit an die API, ein widerrufener zeigt nichts mehr vom
// Turnier; leere Plätze sagen im Klartext, wer kommt - kein „W:A:1“, kein „Freier Slot“, keine „Keine Station“. Seit
// Meilenstein 59 ist es der echte Baum mit Linien; die Karte nennt oben die geplante Zeit („geplant ca. 14:20“).

const apiMock = { get: vi.fn() };
const keepaliveRequest = vi.fn(async () => null);
vi.mock("@/lib/api", () => ({ api: apiMock, keepaliveRequest, resolveMediaUrl: (value) => value }));
vi.mock("@/components/tls/BrandedQRCode", () => ({ BrandedQRCode: ({ value }) => <span data-testid="branded-qr-code" data-value={value} /> }));
vi.mock("@/components/tls/Logo", () => ({ MascotBadge: () => <span data-testid="mascot" /> }));

const BracketTVPage = (await import("./BracketTVPage")).default;

const seed = (n) => ({ type: "seed", seed: n, raw: String(n) });
const winner = (key) => ({ type: "rank", flow: "W", match_key: key, rank: 1, raw: `W:${key}:1` });

const BRACKET = {
  tournament: { id: "t1", slug: "cup", title: "Lions Herbst-Cup", status: "live" },
  registrations: [{ id: "r1", display_name: "NeonFalke" }, { id: "r2", display_name: "KartKönigin" }],
  stages: [{ id: "s1", name: "Turnierbaum", number: 1 }],
  matches_v2: [
    { id: "m1", stage_id: "s1", section: "WB", round: 1, order: 0, match_key: "A", status: "ready", settings: { match_size: 2, qualifiers_per_match: 1 },
      slots: [{ slot: 1, registration_id: "r1", source: seed(1) }, { slot: 2, registration_id: "r2", source: seed(2) }], results: [],
      scheduled_at: "2026-10-10T14:20:00+02:00", duration_minutes: 30 },
    { id: "m2", stage_id: "s1", section: "WB", round: 1, order: 1, match_key: "B", status: "pending", settings: { match_size: 2, qualifiers_per_match: 1 },
      slots: [{ slot: 1, registration_id: null, status: "preview", source: seed(3) }, { slot: 2, registration_id: null, status: "preview", source: seed(4) }], results: [],
      duration_minutes: 30 },
    { id: "m3", stage_id: "s1", section: "WB", round: 2, order: 0, match_key: "C", status: "pending", settings: { match_size: 2, qualifiers_per_match: 1 },
      slots: [{ slot: 1, registration_id: null, status: "pending", source: winner("A") }, { slot: 2, registration_id: null, status: "pending", source: winner("B") }], results: [],
      duration_minutes: 30 },
  ],
};

function renderTv(path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/display/bracket/:id" element={<BracketTVPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  apiMock.get.mockReset();
});

function serve(bracket) {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/tv/settings") return { data: { settings: {} } };
    if (url.startsWith("/tournaments/t1/bracket/display")) return bracket();
    return { data: [] };
  });
}

test("mit Schlüssel im Link fragt der TV mit Schlüssel - und zeigt leere Plätze im Klartext", async () => {
  serve(async () => ({ data: BRACKET }));
  renderTv("/display/bracket/t1?key=nur-anschauen&text_size=large");
  expect(await screen.findByText("Sieger aus A")).toBeInTheDocument();
  expect(apiMock.get).toHaveBeenCalledWith("/tournaments/t1/bracket/display", { params: { key: "nur-anschauen", table: 1 } });
  // Die Stationen mit demselben Schlüssel - auch bei Turnieren „Nur Mitglieder“ (#1822).
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/stations?tournament_id=t1", { params: { key: "nur-anschauen" } }));
  const tv = screen.getByTestId("bracket-tv");
  expect(tv).toHaveTextContent("Sieger aus B");
  expect(tv).toHaveTextContent("NeonFalke");
  for (const old of ["W:A:1", "W:B:1", "Freier Slot", "Keine Station", "Min."]) expect(tv).not.toHaveTextContent(old);
  // Setzplätze vor dem Start bleiben leer: Spiel B hat zwei leise Zeilen ohne Namen.
  const open = screen.getByTestId("tv-match-m2");
  expect(open.querySelectorAll("[data-slot-kind='empty']")).toHaveLength(2);
  expect(open.querySelectorAll("[data-tv-name]")).toHaveLength(0);
  // Kürzel aus zwei Buchstaben, die geplante Zeit im Klartext.
  expect(screen.getByTestId("tv-match-m1")).toHaveTextContent("NF");
  expect(screen.getByTestId("tv-match-m1")).toHaveTextContent("KK");
  expect(screen.getByTestId("tv-match-m1")).toHaveTextContent(/geplant ca\. .*14:20/);
  // Der echte Baum: Winner Bracket als Block, zwischen den Runden Linien, keine Spalten-Seiten mehr.
  expect(screen.getByTestId("tv-tree")).toBeInTheDocument();
  expect(screen.getByTestId("bracket-section-title-wb")).toHaveTextContent("Winner Bracket");
  expect(screen.queryByTestId("tv-column")).not.toBeInTheDocument();
  // Ton gibt es nur mit Einstellung - ohne sie auch kein „Für Ton einmal klicken“.
  expect(screen.queryByTestId("tv-sound-hint")).not.toBeInTheDocument();
  // Der QR-Code zeigt die öffentliche Seite - nie den Schlüssel.
  expect(screen.getByTestId("branded-qr-code").getAttribute("data-value")).not.toContain("nur-anschauen");
  expect(screen.getByTestId("tv-screen")).toHaveAttribute("data-tv-text", "large");
});

test("ein widerrufener Schlüssel zeigt nichts mehr vom Turnier", async () => {
  serve(async () => {
    const error = new Error("forbidden");
    error.response = { status: 403, data: { detail: "Dieser TV-Link gilt nicht mehr." } };
    throw error;
  });
  renderTv("/display/bracket/t1?key=widerrufen");
  expect(await screen.findByTestId("tv-key-refused")).toHaveTextContent("Dieser TV-Link gilt nicht mehr");
  expect(screen.queryByText("Lions Herbst-Cup")).not.toBeInTheDocument();
});

test("Ton beim Ergebnis im Link: der TV bittet einmal klein um einen Klick - danach ist der Hinweis weg", async () => {
  const created = [];
  class FakeAudioContext {
    constructor(options = {}) {
      this.options = options;
      this.state = "suspended";
      created.push(this);
    }

    async resume() {
      this.state = "running";
    }
  }
  window.AudioContext = FakeAudioContext;
  try {
    serve(async () => ({ data: BRACKET }));
    renderTv("/display/bracket/t1?key=nur-anschauen&result_sound=1");
    await screen.findByText("Sieger aus A");
    expect(screen.getByTestId("tv-sound-hint")).toHaveTextContent("Für Ton einmal klicken");
    // Vor dem Klick legt der TV nichts für Ton an - danach ist der Ton bereit.
    expect(created).toHaveLength(0);
    fireEvent.pointerDown(window);
    await waitFor(() => expect(screen.queryByTestId("tv-sound-hint")).not.toBeInTheDocument());
    expect(created[0].state).toBe("running");
  } finally {
    delete window.AudioContext;
  }
});

test("ohne Schlüssel fragt der TV ohne - für die angemeldete Turnierleitung", async () => {
  serve(async () => ({ data: BRACKET }));
  renderTv("/display/bracket/t1");
  await screen.findByText("Sieger aus A");
  // Ohne Schlüssel - nur mit dem Wunsch nach der Tabelle (#2121).
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/tournaments/t1/bracket/display", { params: { table: 1 } }));
});

// ---------------------------------------------------------------- Meilenstein 60 (#1121-#1125)

const NOW_ISO = () => new Date().toISOString();
const inMinutes = (minutes) => new Date(Date.now() + minutes * 60000).toISOString();

function serveAll({ bracket, stations = [], sponsors = [], settings = {} }) {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/tv/settings") return { data: { settings } };
    if (url.startsWith("/tournaments/t1/bracket/display")) return { data: bracket };
    if (url.startsWith("/stations")) return { data: stations };
    if (url.startsWith("/sponsors")) return { data: sponsors };
    return { data: [] };
  });
}

test("#1123: „Pausiert“ zeigt die Pause - mit „Weiter um“ und Countdown; ohne Uhrzeit nur „Kurze Pause“", async () => {
  serveAll({ bracket: { ...BRACKET, tournament: { ...BRACKET.tournament, status: "paused", paused_until: inMinutes(12.5) } } });
  renderTv("/display/bracket/t1?key=k");
  expect(await screen.findByTestId("tv-pause-screen")).toHaveAttribute("data-state", "running");
  expect(screen.getByTestId("tv-pause-headline")).toHaveTextContent(/^Weiter um \d{2}:\d{2}$/);
  expect(screen.getByTestId("tv-pause-countdown")).toHaveTextContent(/noch\s*12:\d{2}/);
  expect(screen.getByTestId("tv-pause-next")).toHaveTextContent("Danach: Winner Bracket, Runde 1 · Spiel A");
  expect(screen.queryByTestId("tv-tree")).not.toBeInTheDocument();
});

test("#1123: ist „Pause bis“ vorbei, steht „Gleich geht es weiter“ statt einer Minuszeit", async () => {
  serveAll({ bracket: { ...BRACKET, tournament: { ...BRACKET.tournament, status: "paused", paused_until: inMinutes(-3) } } });
  renderTv("/display/bracket/t1?key=k");
  expect(await screen.findByTestId("tv-pause-headline")).toHaveTextContent("Gleich geht es weiter");
  expect(screen.queryByTestId("tv-pause-countdown")).not.toBeInTheDocument();
  expect(screen.getByTestId("tv-pause-screen")).not.toHaveTextContent(/-\d/);
});

test("#1123: Check-in läuft - „1 von 2 da“, alle Namen mit Haken, wer fehlt zuerst", async () => {
  const registrations = [{ id: "r1", display_name: "NeonFalke", status: "checked_in" }, { id: "r2", display_name: "KartKönigin", status: "approved" }];
  serveAll({ bracket: { ...BRACKET, registrations, tournament: { ...BRACKET.tournament, status: "check_in", check_in_until: inMinutes(13) } } });
  renderTv("/display/bracket/t1?key=k");
  expect(await screen.findByTestId("tv-checkin-screen")).toBeInTheDocument();
  expect(screen.getByTestId("tv-checkin-count")).toHaveTextContent("1von 2 da");
  expect(screen.getByTestId("tv-check-r1")).toHaveAttribute("data-present", "1");
  expect(screen.getByTestId("tv-check-r2")).toHaveAttribute("data-present", "0");
  expect(screen.getByTestId("tv-checkin-hint")).toHaveTextContent(/Check-in schließt um \d{2}:\d{2}\. Noch nicht da\? Bitte bei der Turnierleitung melden\./);
});

test("#1123: Anmeldung offen - großer QR-Code zur Anmeldung und freie Plätze", async () => {
  serveAll({ bracket: { ...BRACKET, matches_v2: [], seats: { taken: 10, capacity: 16 }, tournament: { ...BRACKET.tournament, status: "registration_open", registration_enabled: true, start_date: inMinutes(120) } } });
  renderTv("/display/bracket/t1?key=k");
  expect(await screen.findByTestId("tv-registration-screen")).toBeInTheDocument();
  expect(screen.getByTestId("tv-registration-seats")).toHaveTextContent("Noch 6 von 16 Plätzen frei");
  const codes = screen.getAllByTestId("branded-qr-code").map((element) => element.getAttribute("data-value"));
  expect(codes).toContain(`${window.location.origin}/tournaments/cup`);
  expect(codes.join(" ")).not.toContain("key");
});

test("#1827: Anmeldung offen und Check-in läuft schon - der TV zeigt weiter den Anmelde-QR (Vor-Ort-Zugang) und die freien Plätze", async () => {
  const tournament = { ...BRACKET.tournament, status: "registration_open", registration_enabled: true, start_date: inMinutes(120),
    max_participants: 16, check_in_from: inMinutes(-5), check_in_until: inMinutes(60) };
  serveAll({ bracket: { ...BRACKET, matches_v2: [], seats: { taken: 3, capacity: 16 }, onsite_path: "/vor-ort#token-1", tournament } });
  renderTv("/display/bracket/t1?key=k");
  expect(await screen.findByTestId("tv-registration-screen")).toBeInTheDocument();
  expect(screen.queryByTestId("tv-checkin-screen")).not.toBeInTheDocument();
  expect(screen.getByTestId("tv-registration-seats")).toHaveTextContent("Noch 13 von 16 Plätzen frei");
  const codes = screen.getAllByTestId("branded-qr-code").map((element) => element.getAttribute("data-value"));
  expect(codes).toContain(`${window.location.origin}/vor-ort#token-1`);
  // Kopf und Bildschirm sagen dasselbe.
  expect(screen.getByTestId("bracket-tv")).toHaveAttribute("data-screen", "registration");
});

test("#1827: ist das Turnier voll, zeigt der TV im Check-in-Zeitraum den Check-in", async () => {
  const tournament = { ...BRACKET.tournament, status: "registration_open", registration_enabled: true, start_date: inMinutes(120),
    max_participants: 2, check_in_from: inMinutes(-5), check_in_until: inMinutes(60) };
  const registrations = [{ id: "r1", display_name: "NeonFalke", status: "checked_in" }, { id: "r2", display_name: "KartKönigin", status: "approved" }];
  serveAll({ bracket: { ...BRACKET, matches_v2: [], registrations, seats: { taken: 2, capacity: 2 }, onsite_path: "/vor-ort#token-1", tournament } });
  renderTv("/display/bracket/t1?key=k");
  expect(await screen.findByTestId("tv-checkin-screen")).toBeInTheDocument();
  expect(screen.getByTestId("tv-checkin-count")).toHaveTextContent("1von 2 da");
});

test("#2892: im Check-in führt der QR zum Vor-Ort-Zugang, solange er gilt", async () => {
  const registrations = [{ id: "r1", display_name: "NeonFalke", status: "checked_in" }];
  serveAll({ bracket: { ...BRACKET, registrations, onsite_path: "/vor-ort#token-1", tournament: { ...BRACKET.tournament, status: "check_in", check_in_until: inMinutes(13) } } });
  renderTv("/display/bracket/t1?key=k");
  expect(await screen.findByTestId("tv-checkin-screen")).toBeInTheDocument();
  const codes = screen.getAllByTestId("branded-qr-code").map((element) => element.getAttribute("data-value"));
  expect(codes).toEqual([`${window.location.origin}/vor-ort#token-1`]);
  expect(screen.getByTestId("tv-footer")).toHaveTextContent("Vor Ort dabei?");
  expect(screen.getByTestId("tv-footer")).toHaveTextContent("QR scannen und vor Ort anmelden");
});

test("#2892: im Check-in ohne Vor-Ort-Zugang bleibt der QR bei der Turnierseite", async () => {
  serveAll({ bracket: { ...BRACKET, onsite_path: null, tournament: { ...BRACKET.tournament, status: "check_in", check_in_until: inMinutes(13) } } });
  renderTv("/display/bracket/t1?key=k");
  expect(await screen.findByTestId("tv-checkin-screen")).toBeInTheDocument();
  const codes = screen.getAllByTestId("branded-qr-code").map((element) => element.getAttribute("data-value"));
  expect(codes.join(" ")).not.toContain("vor-ort");
  expect(codes[0]).toContain(`${window.location.origin}/tournaments/cup`);
  expect(screen.getByTestId("tv-footer")).toHaveTextContent("Jetzt mitfiebern");
});

test("#1121/#1122: ein Link mit nur einer Folie - die Aufruf-Tafel, ohne Balken", async () => {
  const bracket = JSON.parse(JSON.stringify(BRACKET));
  Object.assign(bracket.matches_v2[0], { called_at: NOW_ISO(), station_id: "st-pc-3", station_name: "PC 3" });
  delete bracket.matches_v2[0].scheduled_at;
  serveAll({ bracket, stations: [{ id: "st-pc-3", name: "PC 3", status: "reserved", current_match_id: "m1", called_at: bracket.matches_v2[0].called_at }] });
  renderTv("/display/bracket/t1?key=k&playlist=calls");
  expect(await screen.findByTestId("tv-call-board")).toHaveAttribute("data-count", "1");
  expect(screen.getByTestId("tv-call-station-m1")).toHaveTextContent("PC 3");
  expect(screen.getByTestId("tv-call-m1")).toHaveTextContent("Bitte jetzt zur Station");
  expect(screen.getByTestId("tv-call-clock-m1")).toHaveTextContent(/^[12]:\d{2}$/);
  expect(screen.queryByTestId("tv-slide-bar")).not.toBeInTheDocument();
  // Ohne Baum in der Liste gibt es auch keine Baum-Momente.
  expect(screen.queryByTestId("tv-tree")).not.toBeInTheDocument();
});

test("#1122: ohne Aufrufe zeigt die Aufruf-Tafel „Gerade keine Aufrufe“", async () => {
  serveAll({ bracket: BRACKET });
  renderTv("/display/bracket/t1?key=k&playlist=calls");
  expect(await screen.findByTestId("tv-calls-none")).toHaveTextContent("Gerade keine Aufrufe");
});

test("#1121: mehrere Folien mit Inhalt - der Balken zeigt, wann gewechselt wird", async () => {
  const bracket = JSON.parse(JSON.stringify(BRACKET));
  Object.assign(bracket.matches_v2[0], { called_at: NOW_ISO(), station_id: "st-pc-3", station_name: "PC 3" });
  serveAll({ bracket });
  renderTv("/display/bracket/t1?key=k");
  expect(await screen.findByTestId("tv-tree")).toBeInTheDocument();
  expect(screen.getByTestId("bracket-tv")).toHaveAttribute("data-slide", "tree");
  expect(screen.getByTestId("tv-slide-bar")).toHaveAttribute("data-total", "12000");
});

test("#1125: „Runde 1 präsentiert von“ oben - nur mit Sponsor aus der TV-Liste und nur mit dem Schalter", async () => {
  const bracket = { ...BRACKET, tournament: { ...BRACKET.tournament, round_sponsors: [{ stage_id: "s1", section: "WB", round: 1, sponsor_id: "sp1" }] } };
  serveAll({ bracket, sponsors: [{ id: "sp1", name: "Pixelwerk", logo_url: "/logo.png" }] });
  renderTv("/display/bracket/t1?key=k");
  const presented = await screen.findByTestId("tv-presented-by");
  expect(presented).toHaveTextContent("Runde 1");
  expect(presented).toHaveTextContent("präsentiert von");
  expect(presented.querySelector("[title='Pixelwerk']")).not.toBeNull();
});

test("#1125: mit „präsentiert von“ aus und ohne Laufband - keine Sponsoren am TV", async () => {
  const bracket = { ...BRACKET, tournament: { ...BRACKET.tournament, round_sponsors: [{ stage_id: "s1", section: "WB", round: 1, sponsor_id: "sp1" }] } };
  serveAll({ bracket, sponsors: [{ id: "sp1", name: "Pixelwerk", logo_url: "/logo.png" }] });
  renderTv("/display/bracket/t1?key=k&sponsor_presented=0");
  await screen.findByTestId("tv-tree");
  expect(screen.queryByTestId("tv-presented-by")).not.toBeInTheDocument();
  expect(screen.queryByTestId("sponsor-grid")).not.toBeInTheDocument();
});

test("#1121: bleibt es bei derselben Folie, wird sie nicht neu eingeblendet - nur ihre Zeit beginnt von vorn", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    const bracket = JSON.parse(JSON.stringify(BRACKET));
    Object.assign(bracket.matches_v2[0], { called_at: NOW_ISO(), station_id: "st-pc-3", station_name: "PC 3" });
    serveAll({ bracket, stations: [{ id: "st-pc-3", name: "PC 3", status: "reserved", current_match_id: "m1", called_at: bracket.matches_v2[0].called_at }] });
    renderTv("/display/bracket/t1?key=k&playlist=calls-8");
    const board = await screen.findByTestId("tv-call-board");
    await act(async () => {
      vi.advanceTimersByTime(8100);
    });
    expect(screen.getByTestId("tv-call-board")).toBe(board);
  } finally {
    vi.useRealTimers();
  }
});

test("#1125: ein Link nur mit Sponsor - die Sponsoren stehen dauerhaft und wechseln sich ab, ohne Balken", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  // Vor dem Rendern leeren: fiele der 30-s-Takt erst nach einem späteren Leeren, ginge seine Meldung verloren.
  keepaliveRequest.mockClear();
  try {
    const sponsors = [{ id: "sp1", name: "Pixelwerk", logo_url: "/a.png" }, { id: "sp2", name: "Muster Energie", logo_url: "/b.png" }];
    serveAll({ bracket: BRACKET, sponsors });
    renderTv("/display/bracket/t1?key=k&playlist=sponsor-6");
    expect(await screen.findByTestId("tv-sponsor-moment")).toHaveAttribute("data-sponsor", "sp1");
    expect(screen.getByTestId("bracket-tv")).toHaveAttribute("data-slide", "sponsor");
    // Der Sponsor steht schon vor dem Turnier im Bild, die Bildzeit beginnt erst mit dem Turnier: erst darauf warten,
    // sonst startet der 30-s-Takt unter Last erst während des Weiterstellens und fällt nicht mehr in den Test.
    expect(await screen.findByText("Lions Herbst-Cup")).toBeInTheDocument();
    await act(async () => {
      vi.advanceTimersByTime(6100);
    });
    expect(screen.getByTestId("tv-sponsor-moment")).toHaveAttribute("data-sponsor", "sp2");
    expect(screen.queryByTestId("tv-slide-bar")).not.toBeInTheDocument();
    // Bildzeit (#1955): nach 30 Sekunden meldet der TV nur Sekunden je Sponsor - beide waren im Bild.
    await act(async () => {
      vi.advanceTimersByTime(24000);
    });
    // Unter Last kann der Takt zweimal fallen - gezählt wird über alle Meldungen.
    const beats = keepaliveRequest.mock.calls.filter(([, path]) => path === "/sponsors/bildzeit");
    expect(beats.length).toBeGreaterThanOrEqual(1);
    expect(beats.every(([method, , body]) => method === "POST" && Object.keys(body).sort().join() === "items,tournament_id")).toBe(true);
    const items = beats.flatMap(([, , body]) => body.items);
    expect(items.map((item) => [item.sponsor_id, item.kind])).toEqual(expect.arrayContaining([["sp1", "moment"], ["sp2", "moment"]]));
    expect(items.reduce((sum, item) => sum + item.seconds, 0)).toBeGreaterThanOrEqual(28);
  } finally {
    vi.useRealTimers();
  }
});

test("#1124/#1125: ein Link nur mit Sponsor oder Zahlen, aber nichts davon da - ein ruhiger Satz statt leerer Fläche", async () => {
  serveAll({ bracket: BRACKET, sponsors: [{ id: "sp1", name: "Pixelwerk", logo_url: "/a.png" }] });
  const { unmount } = renderTv("/display/bracket/t1?key=k&playlist=sponsor&sponsor_moment=0");
  expect(await screen.findByTestId("tv-slide-empty")).toHaveTextContent("Sponsoren am TV sind ausgeschaltet");
  unmount();
  renderTv("/display/bracket/t1?key=k&playlist=stats");
  // Noch kein Spiel gespielt: keine Zahlen.
  expect(await screen.findByTestId("tv-slide-empty")).toHaveTextContent("Noch keine Zahlen zum Turnier");
});

// ---------------------------------------------------------------- #1634: Live-Warteschlange je Station
const startedAgo = (minutes) => new Date(Date.now() - minutes * 60000).toISOString();

function queueView({ called = false } = {}) {
  return {
    applies: true,
    reason: null,
    stations: [
      { id: "st1", name: "PC 1", station_text: "Station PC 1", status: "busy", waiting: 1,
        running: { match_id: "m1", state: "running", names: ["NeonFalke", "KartKönigin"], open_slots: 0, label: "Runde 1", started_at: startedAgo(4), duration_minutes: 30 },
        next: { match_id: "m2", state: "queued", names: [], open_slots: 2, label: "Runde 1", forecast: true, forecast_at: inMinutes(30), delay_minutes: 8 } },
      { id: "st2", name: "PC 2", station_text: "Station PC 2", status: called ? "reserved" : "free", waiting: 1, running: null,
        next: { match_id: "m3", state: called ? "called" : "queued", names: [], open_slots: 2, label: "Runde 2", forecast_at: inMinutes(10), report_by: called ? inMinutes(2) : null } },
    ],
    matches: {},
    unplaced: [],
    summary: null,
  };
}

function serveQueue({ bracket = BRACKET, queue = () => queueView() } = {}) {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/tv/settings") return { data: { settings: {} } };
    if (url.startsWith("/tournaments/t1/bracket/display")) return { data: bracket };
    if (url === "/tournaments/t1/live-queue") return { data: queue() };
    return { data: [] };
  });
}

test("#1634: vor Ort mit Stationen wird die Aufruf-Folie zur Warteschlange - je Station Jetzt mit Spielzeit und Als Nächstes", async () => {
  serveQueue();
  renderTv("/display/bracket/t1?key=k&playlist=calls");
  const board = await screen.findByTestId("tv-queue-board");
  expect(apiMock.get).toHaveBeenCalledWith("/tournaments/t1/live-queue", { params: { key: "k" } });
  expect(board).toHaveAttribute("data-count", "2");
  expect(screen.queryByTestId("tv-call-board")).not.toBeInTheDocument();
  const now = screen.getByTestId("tv-queue-now-st1");
  expect(now).toHaveTextContent("NeonFalke vs. KartKönigin");
  expect(now).toHaveTextContent("Spiel A");
  expect(screen.getByTestId("tv-queue-clock-st1")).toHaveTextContent(/^0[34]:\d{2}\s*\/ 30 Min\.$/);
  expect(screen.getByTestId("tv-queue-when-st1")).toHaveTextContent(/^voraussichtlich ca\. \d{2}:\d{2} · \+8 Min\.$/);
  expect(screen.getByTestId("tv-queue-now-st2")).toHaveTextContent("Gerade frei");
  expect(screen.getByTestId("tv-queue-lane-st1")).toHaveAttribute("data-state", "live");
  expect(screen.getByTestId("bracket-tv")).toHaveAttribute("data-slide", "calls");
});

test("#1634: ein Aufruf an der Station - die Warteschlange zieht ohne Neuladen nach (Strom), mit Frist und Countdown", async () => {
  let called = false;
  serveQueue({ queue: () => queueView({ called }) });
  renderTv("/display/bracket/t1?key=k&playlist=calls");
  await screen.findByTestId("tv-queue-board");
  expect(screen.getByTestId("tv-queue-next-st2")).toHaveAttribute("data-state", "queued");
  called = true;
  const { emitApiInvalidation } = await import("@/lib/apiInvalidation");
  await act(async () => {
    emitApiInvalidation({ resource: "tournaments" });
  });
  await waitFor(() => expect(screen.getByTestId("tv-queue-next-st2")).toHaveAttribute("data-state", "called"), { timeout: 3000 });
  expect(screen.getByTestId("tv-queue-lane-st2")).toHaveAttribute("data-state", "called");
  expect(screen.getByTestId("tv-queue-when-st2")).toHaveTextContent(/Aufgerufen · antreten bis \d{2}:\d{2}/);
  expect(screen.getByTestId("tv-queue-left-m3")).toHaveTextContent(/^noch [12]:\d{2}$/);
});

test("#1634: ohne Warteschlange (online, keine Stationen) bleibt die Aufruf-Tafel wie bisher", async () => {
  serveQueue({ queue: () => ({ applies: false, reason: "online", stations: [], matches: {}, summary: null }) });
  renderTv("/display/bracket/t1?key=k&playlist=calls");
  expect(await screen.findByTestId("tv-calls-none")).toHaveTextContent("Gerade keine Aufrufe");
  expect(screen.queryByTestId("tv-queue-board")).not.toBeInTheDocument();
});

test("#1634: scheitert die Warteschlange (alter Server), zeigt der TV den Baum wie bisher - ohne Fehler", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/tv/settings") return { data: { settings: {} } };
    if (url.startsWith("/tournaments/t1/bracket/display")) return { data: BRACKET };
    if (url.endsWith("/live-queue")) throw Object.assign(new Error("nicht gefunden"), { response: { status: 404 } });
    return { data: [] };
  });
  renderTv("/display/bracket/t1?key=k");
  expect(await screen.findByTestId("tv-tree")).toBeInTheDocument();
  await waitFor(() => expect(screen.getByTestId("tv-status")).toHaveTextContent("aktuell"));
  expect(screen.getByTestId("tv-status")).not.toHaveClass("tv-status--error");
});

test("#1634 (Codex): ein Server ohne Warteschlange (404) wird in dieser Sitzung nicht noch einmal gefragt", async () => {
  let asked = 0;
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/tv/settings") return { data: { settings: {} } };
    if (url.startsWith("/tournaments/t1/bracket/display")) return { data: BRACKET };
    if (url.endsWith("/live-queue")) {
      asked += 1;
      throw Object.assign(new Error("nicht gefunden"), { response: { status: 404 } });
    }
    return { data: [] };
  });
  renderTv("/display/bracket/t1?key=k");
  expect(await screen.findByTestId("tv-tree")).toBeInTheDocument();
  await waitFor(() => expect(asked).toBe(1));
  const { emitApiInvalidation } = await import("@/lib/apiInvalidation");
  await act(async () => {
    emitApiInvalidation({ resource: "tournaments" });
  });
  await waitFor(() => expect(apiMock.get.mock.calls.filter(([url]) => String(url).startsWith("/tournaments/t1/bracket/display")).length).toBeGreaterThan(1));
  expect(asked).toBe(1);
});

// #1801: Der TV lädt nur bei Änderungen seines Turniers nach - und, weil sich die Turniere eines Events Stationen
// teilen, bei denen der anderen Turniere desselben Events. Ein Turnier ohne Event teilt keine Station.
test("#1801: eine Änderung eines fremden Turniers lädt den TV nicht nach, eine aus seinem Event schon", async () => {
  serve(async () => ({ data: { ...BRACKET, tournament: { ...BRACKET.tournament, event_id: "e1" } } }));
  renderTv("/display/bracket/t1?key=k");
  expect(await screen.findByTestId("tv-tree")).toBeInTheDocument();
  const displayCalls = () => apiMock.get.mock.calls.filter(([url]) => String(url).startsWith("/tournaments/t1/bracket/display")).length;
  await waitFor(() => expect(screen.getByTestId("tv-status")).toHaveTextContent("aktuell"));
  const before = displayCalls();
  const { emitApiInvalidation } = await import("@/lib/apiInvalidation");
  await act(async () => {
    emitApiInvalidation({ resource: "tournaments", path: "/api/tournaments", tournament_id: "t2", parent_event_id: null });
    emitApiInvalidation({ resource: "matches", path: "/api/matches", tournament_id: "t3", parent_event_id: "e9" });
    await new Promise((resolve) => setTimeout(resolve, 400));
  });
  expect(displayCalls()).toBe(before);

  await act(async () => {
    emitApiInvalidation({ resource: "matches", path: "/api/matches", tournament_id: "t4", parent_event_id: "e1" });
  });
  await waitFor(() => expect(displayCalls()).toBe(before + 1));
  await act(async () => {
    emitApiInvalidation({ resource: "tournaments", path: "/api/tournaments", tournament_id: "t1", parent_event_id: "e1" });
  });
  await waitFor(() => expect(displayCalls()).toBe(before + 2));
});
