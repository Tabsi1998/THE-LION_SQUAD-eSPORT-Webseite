import { readFileSync } from "fs";
import path from "path";
import {
  OWN_BADGE_KINDS,
  OWN_STATUS_STATES,
  STATUS_COLORS,
  STATUS_KIND_ORDER,
  STATUS_KINDS,
  STATUS_STATES,
  STATUS_VARIANTS,
  STILL_STATES,
  ownBadgeKind,
  statusColor,
  statusKind,
  statusLook,
} from "./statusKinds";

// Zustands-Schilder (#1306): die App liest dieselbe Zuordnung wie die Website. docs/status-kinds.json ist die gemeinsame
// Quelle (die Website hält lib/statusKinds.js und styles/system.css gleich), dieser Test hält die Kopie der App gleich.
const SHARED = JSON.parse(readFileSync(path.resolve(__dirname, "../../../docs/status-kinds.json"), "utf8"));
const withoutInfo = (value: Record<string, unknown>) => Object.fromEntries(Object.entries(value).filter(([key]) => !key.startsWith("_")));

test("die zehn Arten mit Wort, Symbol und Farben wie in docs/status-kinds.json", () => {
  expect(STATUS_KINDS).toEqual(SHARED.kinds);
  expect(STATUS_KIND_ORDER).toEqual(Object.keys(SHARED.kinds));
  expect(STATUS_COLORS).toEqual(SHARED.colors);
});

test("die ruhige Spielart wie in docs/status-kinds.json", () => {
  expect(STATUS_VARIANTS).toEqual(Object.fromEntries(Object.entries(SHARED.variants).map(([name, value]) => [name, withoutInfo(value as Record<string, unknown>)])));
});

test("jeder Zustand hat dieselbe Art und dasselbe Wort wie im Web", () => {
  expect(STATUS_STATES).toEqual(SHARED.states);
  expect(OWN_STATUS_STATES).toEqual(SHARED.own);
  expect(STILL_STATES).toEqual(SHARED.still);
  const { _sonst: fallback, ...ownBadge } = SHARED.ownBadge;
  expect(OWN_BADGE_KINDS).toEqual(ownBadge);
  expect(ownBadgeKind("irgendwas")).toBe(fallback);
});

test("jeder Zustand zeigt auf eine der zehn Arten, kein Wort ist ein Rohwert oder GROSS", () => {
  for (const [key, [kind, word, variant]] of Object.entries({ ...STATUS_STATES, ...OWN_STATUS_STATES })) {
    expect([key, STATUS_KIND_ORDER.includes(kind)]).toEqual([key, true]);
    expect(word).not.toMatch(/_/);
    expect(word).not.toBe(word.toUpperCase());
    if (variant) expect(STATUS_VARIANTS[variant][kind]).toBeTruthy();
  }
});

// Fabians Variante C: nur „Anmeldung offen“ und „Check-in offen“ sind gefüllt, „Läuft“ ist das einzige rote Schild.
test("gefüllt sind nur Anmeldung und Check-in, rot ist nur „Läuft“", () => {
  expect(STATUS_KIND_ORDER.filter((kind) => STATUS_KINDS[kind].filled)).toEqual(["registration", "checkin"]);
  const red = STATUS_KIND_ORDER.filter((kind) => [STATUS_KINDS[kind].text, STATUS_KINDS[kind].fill, STATUS_KINDS[kind].border].some((color) => String(color || "").startsWith("live")));
  expect(red).toEqual(["live"]);
});

test("Phasen der Turniere, Events und Fast Laps", () => {
  expect(statusKind("registration_open")).toMatchObject({ kind: "registration", word: "Anmeldung offen", known: true });
  expect(statusKind("check_in")).toMatchObject({ kind: "checkin", word: "Check-in offen" });
  expect(statusKind("live")).toMatchObject({ kind: "live", word: "Läuft", pulse: true });
  expect(statusKind("announced")).toMatchObject({ kind: "soon", word: "Angekündigt" });
  expect(statusKind("day_break")).toMatchObject({ kind: "waiting", word: "Pause" });
  expect(statusKind("results_published")).toMatchObject({ kind: "done", word: "Ergebnisse da" });
  expect(statusKind("cancelled")).toMatchObject({ kind: "cancelled", word: "Abgesagt" });
  expect(statusKind(" LIVE ")).toMatchObject({ kind: "live" });
});

test("eine laufende Saison zeigt „Läuft“ mit stillem Punkt", () => {
  expect(statusKind("active")).toMatchObject({ kind: "live", pulse: false });
});

test("fremde Anmeldungen ruhig, die eigene in der Du-Form", () => {
  expect(statusKind("approved")).toMatchObject({ kind: "joined", word: "Bestätigt", variant: "quiet" });
  expect(statusKind("approved", { own: true })).toMatchObject({ kind: "joined", word: "Du bist dabei", variant: null });
  expect(statusKind("waitlist", { own: true })).toMatchObject({ kind: "waiting", word: "Warteliste" });
});

test("ein unbekannter Zustand zeigt nie den Rohwert", () => {
  expect(statusKind("irgendwas_neues")).toEqual({ kind: "waiting", word: "Unbekannt", known: false, pulse: false, variant: null });
  expect(statusKind(null).word).toBe("Unbekannt");
});

test("Farben aus den Rollen, mit Deckkraft", () => {
  expect(statusColor("live")).toBe("#FF3B30");
  expect(statusColor("live/0.16")).toBe("rgba(255, 59, 48, 0.16)");
  expect(statusColor("white/0.88")).toBe("rgba(255, 255, 255, 0.88)");
  expect(statusColor("onOk")).toBe("#04140D");
  expect(statusColor(null)).toBe("transparent");
  expect(statusLook("joined", "quiet")).toMatchObject({ text: "muted", border: "white/0.24" });
  expect(statusLook("joined")).toMatchObject({ text: "brand", textColor: "#23AAE1" });
});
