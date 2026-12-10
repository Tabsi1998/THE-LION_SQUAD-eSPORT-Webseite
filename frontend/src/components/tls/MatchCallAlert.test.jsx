import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Aufruf-Karte der offenen Website (#1164): kommt mit dem Ereignis der Glocke, zählt herunter, hält den Bildschirm an
// und geht zu, wenn der Aufruf zurückgenommen wird oder das Spiel startet. Erfundene Daten.

const auth = vi.hoisted(() => ({ user: { id: "u-1", ceremony_sound: true } }));
vi.mock("@/context/AuthContext", () => ({ useAuth: () => auth }));
vi.mock("@/seasons/SeasonContext", () => ({ useSeason: () => ({ serverOffset: 0 }) }));
const awake = vi.hoisted(() => ({ started: 0, stopped: 0 }));
vi.mock("@/lib/wakeLock", () => ({
  keepScreenAwake: () => { awake.started += 1; return () => { awake.stopped += 1; }; },
}));
const gong = vi.hoisted(() => ({ played: 0, activated: true, created: 0 }));
vi.mock("@/lib/tvGong", () => ({
  pageActivated: () => gong.activated,
  createGong: () => { gong.created += 1; return { supported: true, unlock: () => Promise.resolve(true), play: () => { gong.played += 1; return true; } }; },
}));

const { MatchCallAlert } = await import("./MatchCallAlert");
await import("./MatchCallAlertCard");
const { resetOverlays, overlayHeld, CALL_OVERLAY } = await import("@/lib/overlayGate");

const NOW = Date.parse("2027-01-31T12:00:00Z");
const CARD = { id: "n1", matchId: "m1", station: "PC 3", body: "Cup: Anna gegen Ben – bitte bis 13:02 an PC 3 antreten.", url: "/matches/m1",
  calledAt: NOW, dueAt: NOW + 2 * 60 * 1000, withdrawn: false };

async function send(detail) {
  await act(async () => { window.dispatchEvent(new CustomEvent("tls-match-call", { detail })); });
}

/** Die Karte lädt nach (#936) - warten, bis sie da ist. */
async function shown() {
  return vi.waitFor(() => screen.getByTestId("match-call-alert"));
}

async function setup() {
  render(<MemoryRouter><MatchCallAlert /></MemoryRouter>);
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date", "setInterval", "clearInterval"] });
  vi.setSystemTime(NOW);
  awake.started = 0;
  awake.stopped = 0;
  gong.played = 0;
  gong.activated = true;
  auth.user = { id: "u-1", ceremony_sound: true };
  resetOverlays();
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

test("der Aufruf steht groß da, zählt herunter und hält den Bildschirm an", async () => {
  await setup();
  expect(screen.queryByTestId("match-call-alert")).toBeNull();
  await send({ show: CARD, close: [] });
  await shown();
  expect(screen.getByTestId("match-call-alert-station").textContent).toBe("Du bist dran: PC 3");
  expect(screen.getByTestId("match-call-alert-clock").textContent).toBe("2:00");
  expect(screen.getByTestId("match-call-alert-open").getAttribute("href")).toBe("/matches/m1");
  // Wach-Sperre, Anmeldung und Gong laufen in Effekten nach dem Zeichnen - erst abwarten, dann prüfen (unter Last
  // war die Karte schon da, die Effekte aber noch nicht gelaufen).
  await vi.waitFor(() => expect(awake.started).toBe(1));
  expect(overlayHeld(CALL_OVERLAY)).toBe(true);
  await vi.waitFor(() => expect(gong.played).toBe(1));

  act(() => { vi.advanceTimersByTime(61 * 1000); });
  expect(screen.getByTestId("match-call-alert-clock").textContent).toBe("0:59");
  act(() => { vi.advanceTimersByTime(60 * 1000); });
  expect(screen.getByTestId("match-call-alert-go").textContent).toBe("Jetzt geht es los");
});

test("„Verstanden“ schließt, gibt den Bildschirm frei und meldet sich ab", async () => {
  await setup();
  await send({ show: CARD, close: [] });
  await shown();
  await vi.waitFor(() => expect(awake.started).toBe(1));
  fireEvent.click(screen.getByTestId("match-call-alert-close"));
  expect(screen.queryByTestId("match-call-alert")).toBeNull();
  expect(awake.stopped).toBe(1);
  expect(overlayHeld(CALL_OVERLAY)).toBe(false);
});

test("zurückgenommen oder gestartet: die Karte dieses Spiels geht zu, die eines anderen bleibt", async () => {
  await setup();
  await send({ show: CARD, close: [] });
  await shown();
  await send({ show: null, close: ["anderes-spiel"] });
  expect(screen.getByTestId("match-call-alert")).toBeTruthy();
  await send({ show: null, close: ["m1"] });
  expect(screen.queryByTestId("match-call-alert")).toBeNull();
});

test("ohne Ton oder vor dem ersten Klick auf die Seite: kein Gong", async () => {
  auth.user = { id: "u-1", ceremony_sound: false };
  await setup();
  await send({ show: CARD, close: [] });
  await shown();
  await act(async () => { await Promise.resolve(); });
  expect(gong.played).toBe(0);
  cleanup();
  auth.user = { id: "u-1", ceremony_sound: true };
  gong.activated = false;
  await setup();
  await send({ show: { ...CARD, id: "n2" }, close: [] });
  await shown();
  await act(async () => { await Promise.resolve(); });
  expect(gong.played).toBe(0);
});

test("ohne Frist: „Jetzt“ statt einer Zahl", async () => {
  await setup();
  await send({ show: { ...CARD, dueAt: null }, close: [] });
  await shown();
  expect(screen.getByTestId("match-call-alert-countdown").textContent).toContain("Jetzt");
});

test("im Querformat am Handy scrollt die Fläche, damit Station und Knöpfe erreichbar bleiben", async () => {
  await setup();
  await send({ show: CARD, close: [] });
  await shown();
  const overlay = screen.getByTestId("match-call-alert");
  expect(overlay.className).toContain("overflow-y-auto");
  expect(overlay.className).not.toContain("items-center");
  expect(screen.getByTestId("match-call-alert-scroll").className).toContain("min-h-full");
});

test("„PC 3“ bricht nicht um, lange Stationsnamen dürfen umbrechen", async () => {
  await setup();
  await send({ show: CARD, close: [] });
  await shown();
  expect(screen.getByText("PC 3").className).toContain("whitespace-nowrap");
  await send({ show: { ...CARD, id: "n9", station: "Konsole hinten links beim Fenster" }, close: [] });
  await vi.waitFor(() => expect(screen.getByTestId("match-call-alert-station").textContent).toContain("Fenster"));
  expect(screen.getByTestId("match-call-alert-station").querySelector(".whitespace-nowrap")).toBeNull();
});

test("viele Aufrufe nacheinander teilen sich einen Ton-Baukasten", async () => {
  await setup();
  for (const id of ["t1", "t2", "t3"]) {
    await send({ show: { ...CARD, id }, close: [] });
    await shown();
    await vi.waitFor(() => expect(screen.getByTestId("match-call-alert")).toBeTruthy());
  }
  fireEvent.click(screen.getByTestId("match-call-alert-close"));
  await send({ show: { ...CARD, id: "t4" }, close: [] });
  await shown();
  expect(gong.created).toBe(1);
});
