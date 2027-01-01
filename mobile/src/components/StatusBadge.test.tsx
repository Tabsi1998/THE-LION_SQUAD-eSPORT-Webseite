import React from "react";
import { AccessibilityInfo, StyleSheet } from "react-native";
import { render, screen, waitFor } from "@testing-library/react-native";
import { StatusBadge } from "./StatusBadge";
import { colors, roles, typeScale } from "../theme";

// Zustands-Chip (#1085): wie im Web steht der Chip ruhig, bei LIVE pulsiert nur der Punkt mit einem Ring. Mit
// "Bewegung reduzieren" bleibt der Punkt ohne Ring; andere Zustaende haben keinen Punkt.

test("live zeigt den Punkt mit Ring, andere Zustaende nicht", async () => {
  const spy = jest.spyOn(AccessibilityInfo, "isReduceMotionEnabled").mockResolvedValue(false);
  render(<StatusBadge phase={{ state: "live", label: "Laeuft" }} />);
  await waitFor(() => expect(spy).toHaveBeenCalled());
  expect(screen.getByTestId("status-live-dot")).toBeTruthy();
  // Normal geschrieben (#2597) - Großbuchstaben nur für kurze Kürzel.
  expect(screen.getByText("Laeuft")).toBeTruthy();
  expect(screen.getByLabelText("Laeuft")).toBeTruthy();
  spy.mockRestore();
  render(<StatusBadge phase={{ state: "registration_open", label: "Anmeldung offen" }} />);
  expect(screen.queryAllByTestId("status-live-dot")).toHaveLength(1);
});

test("mit Bewegung reduzieren bleibt der Punkt, der Ring entfaellt", async () => {
  const spy = jest.spyOn(AccessibilityInfo, "isReduceMotionEnabled").mockResolvedValue(true);
  render(<StatusBadge phase={{ state: "live", label: "Laeuft" }} />);
  await waitFor(() => expect(spy).toHaveBeenCalled());
  const dot = screen.getByTestId("status-live-dot");
  await waitFor(() => expect(dot.children.length).toBe(1));
  spy.mockRestore();
});

// Fast-Lap-Abzeichen (#1797): „ANGEKÜNDIGT“ brach in der App vor dem letzten Buchstaben um. Der Chip bleibt einzeilig,
// zu Langes wird etwas kleiner statt umzubrechen.
test("der Zustand steht normal geschrieben, in der kleinsten Stufe und nie darunter", async () => {
  await render(<StatusBadge phase={{ state: "registration_open", label: "Anmeldung offen" }} />);
  const text = screen.getByTestId("status-badge-text");
  expect(text).toHaveTextContent("Anmeldung offen");
  expect(StyleSheet.flatten(text.props.style).fontSize).toBe(typeScale.label);
  expect(StyleSheet.flatten(text.props.style).textTransform).toBeUndefined();
});

test("der Chip bleibt einzeilig und wird bei Platzmangel kleiner statt umzubrechen", async () => {
  await render(<StatusBadge phase={{ state: "announced", label: "Angekündigt" }} status="upcoming" />);
  const text = screen.getByTestId("status-badge-text");
  expect(text).toHaveTextContent("Angekündigt");
  expect(text.props.numberOfLines).toBe(1);
  expect(text.props.adjustsFontSizeToFit).toBe(true);
  expect(text.props.minimumFontScale).toBeGreaterThanOrEqual(0.75);
});

// Text und Tönung aus derselben Regel (#1869): steht eine Phase da, bestimmt sie beides - wie PhaseBadge im Web. Eine
// Fast Lap mit Status „live“, die laut Phase noch angekündigt ist, stand sonst als „ANGEKÜNDIGT“ in Live-Rot da.
test("eine Phase bestimmt Text und Tönung, der Rohstatus färbt nicht mit", async () => {
  await render(<StatusBadge phase={{ state: "announced", label: "Angekündigt" }} status="live" />);
  const text = screen.getByTestId("status-badge-text");
  expect(text).toHaveTextContent("Angekündigt");
  expect(text).toHaveStyle({ color: colors.cyan });
  expect(screen.queryByTestId("status-live-dot")).toBeNull();
});

test("laufend und beendet: Text und Tönung passen zusammen", async () => {
  const live = await render(<StatusBadge phase={{ state: "live", label: "Läuft" }} status="registration_open" />);
  expect(screen.getByTestId("status-badge-text")).toHaveTextContent("Läuft");
  expect(screen.getByTestId("status-badge-text")).toHaveStyle({ color: colors.live });
  await live.unmount();
  await render(<StatusBadge phase={{ state: "completed", label: "Beendet" }} status="live" />);
  expect(screen.getByTestId("status-badge-text")).toHaveTextContent("Beendet");
  expect(screen.getByTestId("status-badge-text")).toHaveStyle({ color: colors.muted });
});

// Phase → Ton wie PhaseBadge im Web (lib/phaseTone): abgesagt und Entwurf grau, „Anmeldung öffnet“ cyan, Pause
// zwischen zwei Tagen violett.
test.each([
  [{ state: "cancelled", label: "Abgesagt" }, colors.muted],
  [{ state: "draft", label: "Entwurf" }, colors.muted],
  [{ state: "registration_pending", label: "Anmeldung öffnet" }, colors.cyan],
  [{ state: "registration_closed", label: "Anmeldung geschlossen" }, colors.muted],
  [{ state: "day_break", label: "Pause bis zum nächsten Tag" }, roles.event],
])("Phase %p färbt wie im Web", async (phase, color) => {
  await render(<StatusBadge phase={phase} />);
  expect(screen.getByTestId("status-badge-text")).toHaveStyle({ color });
});

// Jede Farbe hat eine Aufgabe (#1305): Orange heißt „Achtung“, Rot nur „läuft gerade“ (auch „belegt“), Grün offen und frei,
// Grau wartet, abgesagt oder abgelehnt. Gold steht an keinem Zustand.
test.each([
  ["Klärung", roles.warn],
  ["Defekt", roles.warn],
  ["Abgesagt", colors.muted],
  ["Abgelehnt", colors.muted],
  ["Nicht erschienen", colors.muted],
  ["Warteliste", colors.muted],
  ["Reserviert", colors.muted],
  ["Wartet auf Freigabe", colors.muted],
  ["Belegt", colors.live],
  ["Frei", roles.ok],
  ["Check-in offen", roles.ok],
])("Status „%s“ nimmt seine Farb-Rolle", async (label, color) => {
  await render(<StatusBadge label={label} />);
  expect(screen.getByTestId("status-badge-text")).toHaveStyle({ color });
});

test("Achtung von Hand: der Ton „warn“ ist Orange", async () => {
  await render(<StatusBadge label="Wunsch: abgelehnt" tone="warn" />);
  expect(screen.getByTestId("status-badge-text")).toHaveStyle({ color: roles.warn });
});

test("ohne Phase färbt weiter der Status", async () => {
  await render(<StatusBadge status="live" />);
  expect(screen.getByTestId("status-badge-text")).toHaveStyle({ color: colors.live });
});

// Countdown nur, wenn es bald so weit ist (#1897): dieselbe Regel wie PhaseBadge im Web (lib/countdownRule).
describe("Countdown im Chip", () => {
  const NOW = Date.parse("2026-10-07T10:00:00+02:00");
  const phase = (target: string, kind = "starts") => ({ state: "announced", label: "Angekündigt", target_at: target, countdown_kind: kind });

  beforeEach(() => {
    jest.useFakeTimers({ now: NOW });
  });
  afterEach(() => {
    jest.useRealTimers();
  });

  test("weit weg: Monat statt „154T 16h“, nah: Tage, morgen, heute, Minuten", async () => {
    const { rerender } = await render(<StatusBadge phase={phase("2027-03-10T14:00:00+01:00")} />);
    expect(screen.getByLabelText("Angekündigt · startet im März")).toBeTruthy();
    await rerender(<StatusBadge phase={phase("2026-11-14T18:00:00+01:00")} />);
    expect(screen.getByLabelText("Angekündigt · startet am Sa 14. November")).toBeTruthy();
    await rerender(<StatusBadge phase={phase("2026-10-10T09:00:00+02:00")} />);
    expect(screen.getByLabelText("Angekündigt · startet in 3 Tagen")).toBeTruthy();
    await rerender(<StatusBadge phase={phase("2026-10-08T14:00:00+02:00", "check_in_opens")} />);
    expect(screen.getByLabelText("Angekündigt · Check-in morgen 14:00")).toBeTruthy();
    await rerender(<StatusBadge phase={phase("2026-10-07T14:00:00+02:00", "registration_closes")} />);
    expect(screen.getByLabelText("Angekündigt · endet heute 14:00")).toBeTruthy();
    await rerender(<StatusBadge phase={phase("2026-10-07T10:45:00+02:00", "check_in_closes")} />);
    expect(screen.getByLabelText("Angekündigt · Check-in endet in 45 Minuten")).toBeTruthy();
    await rerender(<StatusBadge phase={phase("2026-10-10T09:00:00+02:00", "registration_opens")} />);
    expect(screen.getByLabelText("Angekündigt · in 3 Tagen")).toBeTruthy();
  });

  test("ohne Termin oder in der Vergangenheit steht kein Countdown da", async () => {
    const { rerender } = await render(<StatusBadge phase={{ state: "announced", label: "Angekündigt" }} />);
    expect(screen.getByLabelText("Angekündigt")).toBeTruthy();
    await rerender(<StatusBadge phase={phase("2026-10-07T09:00:00+02:00")} />);
    expect(screen.getByLabelText("Angekündigt")).toBeTruthy();
  });
});
