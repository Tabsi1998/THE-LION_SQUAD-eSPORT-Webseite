import React from "react";
import { AccessibilityInfo, StyleSheet } from "react-native";
import { render, screen, waitFor } from "@testing-library/react-native";
import { StatusBadge, statusChip, statusText } from "./StatusBadge";
import { STATUS_KIND_ORDER, STATUS_KINDS, statusLook } from "../lib/statusKinds";
import { roles, typeScale } from "../theme";

// Zustands-Schild (#1306, Fabians Variante C): dieselben zehn Arten wie StatusChip im Web. Symbol und Wort tragen den
// Zustand, nur „Anmeldung offen“ und „Check-in offen“ sind gefüllt, „Läuft“ ist das einzige rote Schild und sein Punkt
// pulsiert leise. Der Countdown steht als kleiner Text daneben, nie im Schild.

const badgeStyle = () => StyleSheet.flatten(screen.getByTestId("status-badge").props.style);
const textStyle = () => StyleSheet.flatten(screen.getByTestId("status-badge-text").props.style);

describe("je Art: Symbol, Farbe und Wort", () => {
  test.each(STATUS_KIND_ORDER)("%s", async (kind) => {
    const spy = jest.spyOn(AccessibilityInfo, "isReduceMotionEnabled").mockResolvedValue(false);
    await render(<StatusBadge kind={kind} />);
    const look = statusLook(kind);
    expect(screen.getByTestId("status-badge-text")).toHaveTextContent(STATUS_KINDS[kind].label);
    expect(textStyle().color).toBe(look.textColor);
    expect(badgeStyle()).toMatchObject({ backgroundColor: look.fillColor, borderColor: look.borderColor, borderStyle: look.borderStyle });
    if (kind === "live") expect(screen.getByTestId("status-live-dot")).toBeTruthy();
    else {
      expect(screen.getByTestId(`status-icon-${kind}`)).toBeTruthy();
      expect(screen.queryByTestId("status-live-dot")).toBeNull();
    }
    expect(textStyle().textDecorationLine).toBe(kind === "cancelled" ? "line-through" : undefined);
    // Vorlesen: das Wort steht da, die Farbe ist nie die einzige Information.
    expect(screen.getByLabelText(STATUS_KINDS[kind].label)).toBeTruthy();
    spy.mockRestore();
  });
});

test("gefüllt fürs Wichtige: dunkle Schrift auf Grün nur bei Anmeldung und Check-in", async () => {
  await render(<StatusBadge status="registration_open" />);
  expect(badgeStyle().backgroundColor).toBe(roles.ok);
  expect(textStyle().color).toBe("#04140D");
});

test("„Läuft“ ist das einzige rote Schild, der Punkt ist rot", async () => {
  const reds = STATUS_KIND_ORDER.filter((kind) => {
    const look = statusLook(kind);
    return [look.textColor, look.fillColor, look.borderColor].some((color) => color.includes("255, 59, 48") || color === roles.live);
  });
  expect(reds).toEqual(["live"]);
  await render(<StatusBadge status="live" />);
  expect(StyleSheet.flatten(screen.getByTestId("status-live-dot-core").props.style).backgroundColor).toBe(roles.live);
});

test("der Punkt pulsiert mit einem Ring, mit „Bewegung reduzieren“ steht er still", async () => {
  const spy = jest.spyOn(AccessibilityInfo, "isReduceMotionEnabled").mockResolvedValue(false);
  const live = await render(<StatusBadge phase={{ state: "live", label: "Läuft" }} />);
  await waitFor(() => expect(spy).toHaveBeenCalled());
  await waitFor(() => expect(screen.getByTestId("status-live-dot").children.length).toBe(2));
  await live.unmount();
  spy.mockResolvedValue(true);
  await render(<StatusBadge phase={{ state: "live", label: "Läuft" }} />);
  await waitFor(() => expect(screen.getByTestId("status-live-dot").children.length).toBe(1));
  spy.mockRestore();
});

test("eine laufende Saison zeigt „Läuft“ mit stillem Punkt", async () => {
  const spy = jest.spyOn(AccessibilityInfo, "isReduceMotionEnabled").mockResolvedValue(false);
  await render(<StatusBadge status="active" />);
  await waitFor(() => expect(spy).toHaveBeenCalled());
  expect(screen.getByTestId("status-badge-text")).toHaveTextContent("Läuft");
  expect(screen.getByTestId("status-live-dot").children.length).toBe(1);
  spy.mockRestore();
});

test("normal geschrieben, in der Schild-Stufe und nie kleiner als 12", async () => {
  await render(<StatusBadge phase={{ state: "registration_open", label: "Anmeldung offen" }} />);
  expect(textStyle().fontSize).toBe(typeScale.label);
  expect(textStyle().fontSize).toBeGreaterThanOrEqual(12);
  expect(textStyle().textTransform).toBeUndefined();
});

// Fast-Lap-Schild (#1797): „ANGEKÜNDIGT“ brach in der App vor dem letzten Buchstaben um. Das Schild bleibt einzeilig,
// zu Langes wird etwas kleiner statt umzubrechen.
test("das Schild bleibt einzeilig und wird bei Platzmangel kleiner statt umzubrechen", async () => {
  await render(<StatusBadge phase={{ state: "announced", label: "Angekündigt" }} status="upcoming" />);
  const text = screen.getByTestId("status-badge-text");
  expect(text).toHaveTextContent("Angekündigt");
  expect(text.props.numberOfLines).toBe(1);
  expect(text.props.adjustsFontSizeToFit).toBe(true);
  expect(text.props.minimumFontScale).toBeGreaterThanOrEqual(0.75);
});

// Text und Art aus derselben Regel (#1869): steht eine Phase da, bestimmt sie beides. Eine Fast Lap mit Status „live“, die
// laut Phase noch angekündigt ist, stand sonst in Live-Rot da.
test("eine Phase bestimmt Wort und Art, der Rohstatus färbt nicht mit", async () => {
  await render(<StatusBadge phase={{ state: "announced", label: "Angekündigt" }} status="live" />);
  expect(screen.getByTestId("status-badge-text")).toHaveTextContent("Angekündigt");
  expect(screen.getByTestId("status-icon-soon")).toBeTruthy();
  expect(screen.queryByTestId("status-live-dot")).toBeNull();
});

// Wie PhaseBadge im Web: der Server hat eigene Wörter (public_phase, event_days) - ein bekannter Zustand zeigt trotzdem das
// Wort der Tabelle, das Server-Wort bleibt nur für Unbekanntes. Die Tagesangabe mehrtägiger Events steht daneben.
test("bekannter Zustand: das Wort der Tabelle statt des Server-Worts", () => {
  expect(statusText({ phase: { state: "results_published", label: "Ergebnisse veröffentlicht" } })).toBe("Ergebnisse da");
  expect(statusText({ phase: { state: "day_break", label: "Pause bis zum nächsten Tag" } })).toBe("Pause");
  expect(statusText({ phase: { state: "live", label: "Tag 2/3 läuft" } })).toBe("Läuft");
  expect(statusText({ phase: { state: "ganz_neu", label: "Sonderrunde" } })).toBe("Sonderrunde");
  expect(statusText({ phase: { state: "ganz_neu" } })).toBe("Unbekannt");
  // Ein eigenes Wort der Stelle (z. B. der Liga-Stand) geht weiter vor.
  expect(statusText({ label: "Spielbetrieb · pausiert", phase: { state: "paused", label: "Spielbetrieb · pausiert" } })).toBe("Spielbetrieb · pausiert");
});

test("mehrtägig: „Tag 2/3“ steht neben dem Schild, nicht darin", async () => {
  const live = await render(<StatusBadge phase={{ state: "live", label: "Tag 2/3 läuft" }} />);
  expect(screen.getByTestId("status-badge-text")).toHaveTextContent("Läuft");
  expect(screen.getByTestId("status-badge-meta")).toHaveTextContent("Tag 2/3");
  await live.unmount();
  const pause = await render(<StatusBadge phase={{ state: "day_break", label: "Tag 2/3" }} />);
  expect(screen.getByTestId("status-badge-text")).toHaveTextContent("Pause");
  expect(screen.getByTestId("status-badge-meta")).toHaveTextContent("Tag 2/3");
  await pause.unmount();
  await render(<StatusBadge phase={{ state: "live", label: "Läuft" }} />);
  expect(screen.queryByTestId("status-badge-meta")).toBeNull();
});

test("ohne Phase bestimmt der Status, ohne Wort der Stelle das Wort der Tabelle", async () => {
  await render(<StatusBadge status="in_progress" />);
  expect(screen.getByTestId("status-badge-text")).toHaveTextContent("Läuft");
  expect(screen.getByTestId("status-live-dot")).toBeTruthy();
});

test("kein Rohwert sichtbar: Unbekanntes wartet ruhig mit „Unbekannt“", async () => {
  await render(<StatusBadge status="irgendwas_neues" />);
  expect(screen.getByTestId("status-badge-text")).toHaveTextContent("Unbekannt");
  expect(screen.getByTestId("status-icon-waiting")).toBeTruthy();
});

test("fremde Anmeldung ruhig grau, die eigene in Cyan und in der Du-Form", async () => {
  const other = await render(<StatusBadge status="approved" />);
  expect(screen.getByTestId("status-badge-text")).toHaveTextContent("Bestätigt");
  expect(textStyle().color).toBe(roles.muted);
  await other.unmount();
  await render(<StatusBadge status="approved" own />);
  expect(screen.getByTestId("status-badge-text")).toHaveTextContent("Du bist dabei");
  expect(textStyle().color).toBe(roles.brand);
});

test("eine Art von Hand geht vor, das Wort der Stelle bleibt", () => {
  expect(statusChip({ kind: "problem", label: "Wunsch: abgelehnt" })).toMatchObject({ kind: "problem", word: "Wunsch: abgelehnt" });
  expect(statusChip({ kind: "done" })).toMatchObject({ kind: "done", word: "Beendet" });
  expect(statusText({ phase: { state: "check_in" } })).toBe("Check-in offen");
});

// Countdown nur, wenn es bald so weit ist (#1897), nach derselben Regel wie im Web (lib/countdownRule) - als kleiner Text
// neben dem Schild, nie darin.
describe("Countdown neben dem Schild", () => {
  const NOW = Date.parse("2026-10-07T10:00:00+02:00");
  const phase = (target: string, kind = "starts") => ({ state: "announced", label: "Angekündigt", target_at: target, countdown_kind: kind });

  beforeEach(() => {
    jest.useFakeTimers({ now: NOW });
  });
  afterEach(() => {
    jest.useRealTimers();
  });

  test("das Schild trägt nur den Zustand, der Countdown steht daneben", async () => {
    await render(<StatusBadge phase={phase("2026-10-10T09:00:00+02:00")} />);
    expect(screen.getByTestId("status-badge-text")).toHaveTextContent("Angekündigt", { exact: true });
    expect(screen.getByTestId("status-badge-meta")).toHaveTextContent("startet in 3 Tagen");
    expect(screen.getByLabelText("Angekündigt, startet in 3 Tagen")).toBeTruthy();
  });

  test("weit weg: Monat statt „154T 16h“, nah: Tage, morgen, heute, Minuten", async () => {
    const { rerender } = await render(<StatusBadge phase={phase("2027-03-10T14:00:00+01:00")} />);
    expect(screen.getByLabelText("Angekündigt, startet im März")).toBeTruthy();
    await rerender(<StatusBadge phase={phase("2026-11-14T18:00:00+01:00")} />);
    expect(screen.getByLabelText("Angekündigt, startet am Sa 14. November")).toBeTruthy();
    await rerender(<StatusBadge phase={phase("2026-10-10T09:00:00+02:00")} />);
    expect(screen.getByLabelText("Angekündigt, startet in 3 Tagen")).toBeTruthy();
    await rerender(<StatusBadge phase={phase("2026-10-08T14:00:00+02:00", "check_in_opens")} />);
    expect(screen.getByLabelText("Angekündigt, Check-in morgen 14:00")).toBeTruthy();
    await rerender(<StatusBadge phase={phase("2026-10-07T14:00:00+02:00", "registration_closes")} />);
    expect(screen.getByLabelText("Angekündigt, endet heute 14:00")).toBeTruthy();
    await rerender(<StatusBadge phase={phase("2026-10-07T10:45:00+02:00", "check_in_closes")} />);
    expect(screen.getByLabelText("Angekündigt, Check-in endet in 45 Minuten")).toBeTruthy();
    await rerender(<StatusBadge phase={phase("2026-10-10T09:00:00+02:00", "registration_opens")} />);
    expect(screen.getByLabelText("Angekündigt, in 3 Tagen")).toBeTruthy();
  });

  test("ohne Termin oder in der Vergangenheit steht kein Countdown da", async () => {
    const { rerender } = await render(<StatusBadge phase={{ state: "announced", label: "Angekündigt" }} />);
    expect(screen.getByLabelText("Angekündigt")).toBeTruthy();
    expect(screen.queryByTestId("status-badge-meta")).toBeNull();
    await rerender(<StatusBadge phase={phase("2026-10-07T09:00:00+02:00")} />);
    expect(screen.getByLabelText("Angekündigt")).toBeTruthy();
  });
});
