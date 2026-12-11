import { act, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { hallEvent } from "../../../e2e/fixtures/tvHall.mjs";

// Hallen-Tafel (#1126) und Aufruf-Tafel eines Events (#1122): Tagesplan mit „jetzt“-Linie und „Tag 2 von 3“, alle
// Stationen - reserviert heißt „Aufgerufen“, nicht „Belegt“ -, was läuft und was als Nächstes kommt. Kein Schreibfehler.
// Seit #1822: mit Anzeige-Schlüssel des Events auch Turniere „Nur Mitglieder“ in einer Abfrage; ohne Schlüssel keine
// Abfragen, die absehbar 401/403 liefern.

const apiMock = { get: vi.fn() };
const keepaliveRequest = vi.fn(async () => null);
const auth = { current: null };
vi.mock("@/lib/api", () => ({ api: apiMock, keepaliveRequest, resolveMediaUrl: (value) => value }));
vi.mock("@/components/tls/BrandedQRCode", () => ({ BrandedQRCode: ({ value }) => <span data-testid="branded-qr-code" data-value={value} /> }));
vi.mock("@/components/tls/Logo", () => ({ MascotBadge: () => <span data-testid="mascot" /> }));
vi.mock("@/context/AuthContext", async (importOriginal) => ({ ...(await importOriginal()), useOptionalAuth: () => auth.current }));

const EventTVPage = (await import("./EventTVPage")).default;
const EventCallsTVPage = (await import("./EventCallsTVPage")).default;

function serve({ event, stations, brackets }) {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/tv/settings") return { data: { settings: {} } };
    if (url === "/events/event-1") return { data: event };
    if (url.startsWith("/stations?event_id=")) return { data: stations };
    if (url.startsWith("/stations?tournament_id=")) return { data: [] };
    const bracket = /\/tournaments\/(t\d)\/bracket/.exec(url);
    if (bracket) {
      if (!brackets[bracket[1]]) throw Object.assign(new Error("fehlt"), { response: { status: 404 } });
      return { data: brackets[bracket[1]] };
    }
    return { data: [] };
  });
}

function renderAt(path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/display/event/:id" element={<EventTVPage />} />
        <Route path="/display/event/:id/calls" element={<EventCallsTVPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

// Die Testdaten legen den Tag in Wiener Zeit an (Turniere 12 bis 17 Uhr, das Abend-Turnier ab 18 Uhr). Die Uhr steht
// deshalb fest auf 14:32 - sonst hinge das Ergebnis davon ab, um welche Uhrzeit der Test läuft.
const NOW = Date.parse("2026-10-07T14:32:00+02:00");

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(NOW);
  apiMock.get.mockReset();
  auth.current = null;
});

const requested = () => apiMock.get.mock.calls.map(([url]) => url);
const refusal = (status) => Object.assign(new Error(String(status)), { response: { status } });

test("#1822: mit Schlüssel holt die Aufruf-Tafel alles in einer Abfrage - auch den Aufruf aus dem Cup „Nur Mitglieder“", async () => {
  const hall = hallEvent({ now: Date.now(), stations: 12 });
  // Der Kart-Sprint ist „Nur Mitglieder“: ohne Schlüssel steht er nirgends, mit Schlüssel liefert der Server ihn mit.
  const membersCup = { ...hall.brackets.t2, tournament: { ...hall.brackets.t2.tournament, title: "Probelauf-Cup" } };
  apiMock.get.mockImplementation(async (url, config) => {
    if (url === "/tv/settings") return { data: { settings: {} } };
    if (url === "/events/event-1/display" && config?.params?.key === "hallen-schluessel") {
      return { data: { event: hall.event, stations: hall.stations, brackets: [hall.brackets.t1, membersCup], display_key: true } };
    }
    throw refusal(404);
  });
  renderAt("/display/event/event-1/calls?key=hallen-schluessel");
  const board = await screen.findByTestId("tv-call-board");
  const called = hall.stations.filter((station) => station.status === "reserved");
  expect(Number(board.getAttribute("data-count"))).toBe(called.length);
  expect(screen.getByTestId("event-calls-tv")).toHaveTextContent("Probelauf-Cup");
  // Keine Abfrage am Schlüssel vorbei: weder die Event-Seite noch ein Baum oder die Stationen einzeln.
  expect(requested().filter((url) => url !== "/tv/settings")).toEqual(["/events/event-1/display"]);
});

test("#1822/#2719: der Stationsname auf der Aufruf-Tafel bleibt ganz - Schrift nach dem längsten Wort, nie „…“", async () => {
  const hall = hallEvent({ now: Date.now(), stations: 12 });
  const [first] = hall.stations.filter((station) => station.status === "reserved");
  Object.assign(first, { name: "Rennsimulatorplatz 3", label: "Rennsimulatorplatz 3" });
  serve(hall);
  renderAt("/display/event/event-1/calls");
  await screen.findByTestId("tv-call-board");
  const shown = screen.getAllByTestId(/^tv-call-station-/).find((element) => element.textContent.startsWith("Rennsim"));
  expect(shown).toHaveTextContent("Rennsimulatorplatz 3");
  expect(shown.style.getPropertyValue("--tv-station-chars")).toBe("18");
  expect(shown).toHaveAttribute("data-fit", "long");
});

test("#1822: ein widerrufener Schlüssel - die Tafel zeigt nichts mehr vom Event, nur wie es weitergeht", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/tv/settings") return { data: { settings: {} } };
    if (url === "/events/event-1/display") throw refusal(403);
    throw refusal(404);
  });
  renderAt("/display/event/event-1?key=widerrufen");
  expect(await screen.findByTestId("tv-key-refused")).toHaveTextContent("Dieser TV-Link gilt nicht mehr");
  expect(screen.queryByTestId("event-tv")).not.toBeInTheDocument();
});

test("#1822: ohne Schlüssel und ohne Anmeldung fragt die Tafel die Daten der Turnierleitung gar nicht erst an - keine 401-Flut", async () => {
  const hall = hallEvent({ now: Date.now(), stations: 12 });
  serve(hall);
  renderAt("/display/event/event-1/calls");
  await screen.findByTestId("tv-call-board");
  const { emitApiInvalidation } = await import("@/lib/apiInvalidation");
  const before = requested().length;
  await act(async () => {
    emitApiInvalidation({ resource: "matches" });
  });
  await waitFor(() => expect(requested().length).toBeGreaterThan(before));
  expect(requested().some((url) => url.includes("/bracket/display"))).toBe(false);
  expect(requested()).toContain("/tournaments/t1/bracket");
});

test("#1822: angemeldet, aber ohne Turnierleitung - nach der ersten Absage fragt die Tafel nur noch die öffentliche Ansicht", async () => {
  auth.current = { user: { id: "u1", display_name: "Mitglied" } };
  const hall = hallEvent({ now: Date.now(), stations: 12 });
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/tv/settings") return { data: { settings: {} } };
    if (url === "/events/event-1") return { data: hall.event };
    if (url.startsWith("/stations?event_id=")) return { data: hall.stations };
    if (url.startsWith("/stations?tournament_id=")) return { data: [] };
    if (url.endsWith("/bracket/display")) throw refusal(403);
    const bracket = /\/tournaments\/(t\d)\/bracket$/.exec(url);
    if (bracket) return { data: hall.brackets[bracket[1]] };
    return { data: [] };
  });
  renderAt("/display/event/event-1/calls");
  await screen.findByTestId("tv-call-board");
  const asked = requested().filter((url) => url.endsWith("/bracket/display")).length;
  expect(asked).toBeGreaterThan(0);
  const { emitApiInvalidation } = await import("@/lib/apiInvalidation");
  const before = requested().length;
  await act(async () => {
    emitApiInvalidation({ resource: "matches" });
  });
  await waitFor(() => expect(requested().length).toBeGreaterThan(before));
  expect(requested().filter((url) => url.endsWith("/bracket/display")).length).toBe(asked);
});

afterEach(() => {
  vi.useRealTimers();
});

test("die Hallen-Tafel: Tagesplan, alle Stationen mit Stand, reserviert zählt als „aufgerufen“", async () => {
  const hall = hallEvent({ now: Date.now(), stations: 12 });
  serve(hall);
  renderAt("/display/event/event-1");
  expect(await screen.findByTestId("tv-day-plan")).toBeInTheDocument();
  await screen.findAllByTestId("tv-station");
  const counts = screen.getByTestId("tv-station-counts").textContent;
  expect(counts).toMatch(/\d+ belegt/);
  expect(counts).toMatch(/\d+ aufgerufen/);
  expect(counts).toMatch(/1 defekt/);
  // Eine reservierte Station steht als „Aufgerufen“ mit Spiel und Namen da, nicht als „Belegt“.
  const reserved = hall.stations.find((station) => station.status === "reserved");
  const cell = document.querySelector(`[data-station='${reserved.id}']`);
  if (cell) {
    expect(cell).toHaveAttribute("data-state", "called");
    expect(within(cell).getByText("Aufgerufen")).toBeInTheDocument();
  }
  expect(screen.getByTestId("tv-now")).toHaveTextContent("Jetzt läuft");
  expect(screen.getByTestId("tv-next")).toHaveTextContent("Abend-Turnier");
  expect(screen.getByTestId("event-tv")).not.toHaveTextContent("verknuepft");
});

test("#1955: Bildzeit am Event-TV - der Sponsor-Moment wird mit der Event-Kennung gemeldet, nur in Sekunden", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.setSystemTime(NOW);
  keepaliveRequest.mockClear();
  try {
    const hall = hallEvent({ now: Date.now(), stations: 6 });
    serve(hall);
    const fallback = apiMock.get.getMockImplementation();
    apiMock.get.mockImplementation(async (url, config) => {
      if (url === "/sponsors?placement=tv") return { data: [{ id: "sp1", name: "Pixelwerk", logo_url: "/a.png", tier: "gold" }] };
      return fallback(url, config);
    });
    renderAt("/display/event/event-1");
    await screen.findByTestId("tv-day-plan");
    // Der erste Sponsor-Moment kommt nach dem ersten Takt (Standard: alle 3 Minuten) und steht 6 Sekunden.
    await act(async () => {
      vi.advanceTimersByTime(3 * 60 * 1000 + 1500);
    });
    expect(await screen.findByTestId("tv-sponsor-moment")).toHaveAttribute("data-sponsor", "sp1");
    // Erst den Moment enden lassen (der TV zeichnet neu), dann bis über den 30-s-Takt hinaus.
    await act(async () => {
      vi.advanceTimersByTime(7000);
    });
    expect(screen.queryByTestId("tv-sponsor-moment")).not.toBeInTheDocument();
    await act(async () => {
      vi.advanceTimersByTime(30000);
    });
    const beats = keepaliveRequest.mock.calls.filter(([, path]) => path === "/sponsors/bildzeit");
    expect(beats.length).toBeGreaterThanOrEqual(1);
    expect(beats.every(([method, , body]) => method === "POST" && Object.keys(body).sort().join() === "event_id,items")).toBe(true);
    expect(beats.every(([, , body]) => body.event_id === hall.event.id)).toBe(true);
    const items = beats.flatMap(([, , body]) => body.items);
    expect(items.every((item) => item.sponsor_id === "sp1" && item.kind === "moment")).toBe(true);
    const seconds = items.reduce((sum, item) => sum + item.seconds, 0);
    expect(seconds).toBeGreaterThanOrEqual(5);
    expect(seconds).toBeLessThanOrEqual(8);
  } finally {
    vi.useRealTimers();
  }
});

test("mehrtägiges Event: „Tag 2 von 3“ oben", async () => {
  serve(hallEvent({ now: Date.now(), stations: 6, multiDay: true }));
  renderAt("/display/event/event-1");
  expect(await screen.findByTestId("tv-event-day")).toHaveTextContent(/Tag 2 von 3 · \w+/);
});

test("ein Event ohne Turniere: richtig geschrieben, ohne „verknuepften“", async () => {
  serve({ event: { id: "event-1", name: "Leeres Event", status: "scheduled", start_date: new Date().toISOString(), tournaments: [], f1_challenges: [] }, stations: [], brackets: {} });
  renderAt("/display/event/event-1");
  expect(await screen.findByText("Keine verknüpften Turniere oder Fast Laps")).toBeInTheDocument();
  expect(screen.getByText("Keine Stationen für dieses Event")).toBeInTheDocument();
});

test("die Aufruf-Tafel eines Events: Aufrufe aus allen Turnieren, mit Turnier", async () => {
  const hall = hallEvent({ now: Date.now(), stations: 12 });
  serve(hall);
  renderAt("/display/event/event-1/calls");
  const board = await screen.findByTestId("tv-call-board");
  const called = hall.stations.filter((station) => station.status === "reserved");
  expect(Number(board.getAttribute("data-count"))).toBe(called.length);
  expect(board).toHaveTextContent("Lions Herbst-Cup");
  expect(screen.getByTestId("event-calls-tv")).toHaveTextContent("Aufrufe");
});

test("#1564: dieselbe Station aus Event und Turnier steht nur einmal da - der lebhafteste Stand zählt", async () => {
  const hall = hallEvent({ now: Date.now(), stations: 6 });
  // Heute legt jedes Turnier seine Stationen selbst an: dieselben Namen und Geräte noch einmal, mit eigener Kennung.
  const copies = hall.stations.map((station) => ({ ...station, id: `${station.id}-kopie`, status: "free", current_match_id: null }));
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/tv/settings") return { data: { settings: {} } };
    if (url === "/events/event-1") return { data: hall.event };
    if (url.startsWith("/stations?event_id=")) return { data: hall.stations };
    if (url.startsWith("/stations?tournament_id=")) return { data: copies };
    const bracket = /\/tournaments\/(t\d)\/bracket/.exec(url);
    if (bracket) return { data: hall.brackets[bracket[1]] };
    return { data: [] };
  });
  renderAt("/display/event/event-1");
  await screen.findAllByTestId("tv-station");
  expect(screen.getAllByTestId("tv-station")).toHaveLength(6);
  const busy = hall.stations.find((station) => station.status === "busy" || station.status === "in_use");
  if (busy) expect(document.querySelector(`[data-station='${busy.id}']`)).toHaveAttribute("data-state", "busy");
});

test("#1564: „Als Nächstes“ in der Halle nennt das nächste Spiel mit Prognose und Station", async () => {
  serve(hallEvent({ now: Date.now(), stations: 6 }));
  renderAt("/display/event/event-1");
  const next = await screen.findByTestId("tv-next-match");
  // Mit Uhrzeit „ca. 16:40 · PC 4“, ohne geplante Zeit nur die Station.
  expect(next).toHaveTextContent(/Spiel [A-Z]+ · (ca\. \d{2}:\d{2} · )?PC \d/);
});

test("#1888: die Statuspille oben folgt der öffentlichen Phase - ein stehen gebliebenes „live“ nach dem Ende zeigt „Beendet“", async () => {
  const hall = hallEvent({ now: Date.now(), stations: 4 });
  serve({ ...hall, event: { ...hall.event, status: "live", public_phase: { state: "completed", label: "Beendet" } } });
  renderAt("/display/event/event-1");
  const pill = await screen.findByTestId("tv-event-status");
  expect(pill).toHaveTextContent("Beendet");
  expect(pill).not.toHaveTextContent("Live");
  expect(pill.querySelector(".tv-live-dot")).toBeNull();
  expect(pill).not.toHaveClass("tv-pill--live");
});

test("#1888: läuft das Event öffentlich, zeigt die Pille „Läuft“ mit Punkt - auch ohne Rohstatus „live“", async () => {
  const hall = hallEvent({ now: Date.now(), stations: 4 });
  serve({ ...hall, event: { ...hall.event, status: "scheduled", public_phase: { state: "live", label: "Läuft" } } });
  renderAt("/display/event/event-1");
  const pill = await screen.findByTestId("tv-event-status");
  // Dieselbe Art wie auf der Website (#1306): rot, Punkt, das Wort „Läuft“.
  expect(pill).toHaveTextContent(/^Läuft$/);
  expect(pill).toHaveAttribute("data-kind", "live");
  expect(pill.querySelector(".tv-live-dot")).not.toBeNull();
});

test("#1888: zwischen zwei Tagen steht die Pause, kein Fachwort", async () => {
  const hall = hallEvent({ now: Date.now(), stations: 4 });
  serve({ ...hall, event: { ...hall.event, status: "live", public_phase: { state: "day_break", label: "Tag 1/2" } } });
  renderAt("/display/event/event-1");
  const pill = await screen.findByTestId("tv-event-status");
  expect(pill).toHaveTextContent("Pause");
  expect(pill).not.toHaveTextContent("day_break");
  expect(pill.querySelector(".tv-live-dot")).toBeNull();
});
