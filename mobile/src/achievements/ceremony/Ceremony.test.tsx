import React from "react";
import { act, fireEvent, render, screen, within } from "@testing-library/react-native";
import { Ceremony } from "./Ceremony";
import { CeremonyHost } from "./CeremonyHost";
import { createCeremonyQueue } from "./queue";
import { type CeremonyTier, impactAt, planCeremony } from "./select";
import { spawnParticles, stepParticles, particleOpacity } from "./particles";
import { appActiveStore } from "../medalMotion";

// Die Verleihung der App (E13, #623; neu seit „Erfolge neu, Stufe 4“, #2742, wie Stufe 2 im Web): Einschlag je Material,
// Sammel-Verleihung ab zwei Erfolgen mit „Einzeln ansehen“ (offen bis zum Tippen), Überspringen mit Zähler, Zeile
// „Wofür“, Legendär mit Bannern; Level-Aufstieg mit aufbrechender Zahl, „Bewegung reduzieren“ nur mit Einblenden.

jest.mock("@expo/vector-icons", () => {
  const { Text } = require("react-native");
  return { Ionicons: ({ name }: { name: string }) => <Text>{`icon:${name}`}</Text> };
});
jest.mock("../../auth/AuthContext", () => ({ useAuth: () => ({ user: { id: "u1" } }) }));
const mockPlay = jest.fn(async (..._args: unknown[]) => true);
const mockWriteMuted = jest.fn(async (..._args: unknown[]) => {});
jest.mock("./sounds", () => ({
  playCeremonySound: (...args: unknown[]) => mockPlay(...args),
  readCeremonySoundPrefs: async () => ({ muted: false, volume: 80 }),
  writeCeremonyMuted: (...args: unknown[]) => mockWriteMuted(...args),
}));
const mockNavigate = jest.fn();
jest.mock("../../navigation/rootNavigation", () => ({ openDetail: (...args: unknown[]) => mockNavigate(...args) }));
const mockShare = jest.fn(async (..._args: unknown[]) => {});
jest.mock("../share", () => ({ shareAchievement: (...args: unknown[]) => mockShare(...args) }));

// Der Rahmen im Aufstiegs-Moment ist für Vorleser Schmuck (die Überschrift sagt alles) - Tests sehen ihn trotzdem.
const HIDDEN = { includeHiddenElements: true };
const tier = (code: string, material: string, rank: number, category: string, extra: Partial<CeremonyTier> = {}): CeremonyTier => ({ code, name: `Stufe ${code}`, material, rank, category, points: rank * 10, group_name: "Gruppe", ...extra });

async function show(pkg: Parameters<typeof planCeremony>[0], props: Partial<React.ComponentProps<typeof Ceremony>> = {}) {
  const plan = planCeremony(pkg)!;
  const onClose = jest.fn();
  const rendered = await render(<Ceremony plan={plan} onClose={onClose} autoClose={false} {...props} />);
  return { plan, onClose, rendered };
}

beforeEach(() => {
  jest.useFakeTimers();
  mockNavigate.mockReset();
  mockPlay.mockClear();
  mockWriteMuted.mockClear();
  mockShare.mockClear();
});
afterEach(() => jest.useRealTimers());

test("ein Erfolg: die Medaille schlägt je Material ein - Wellen, Blitz und ein Stoß beim Aufsetzen", async () => {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const Haptics = require("expo-haptics");
  Haptics.impactAsync.mockClear();
  const wood = await show({ tiers: [tier("w", "wood", 1, "match")] });
  expect(screen.getByTestId("ceremony-impact")).toBeTruthy();
  expect(screen.getAllByTestId("ceremony-ring")).toHaveLength(1);
  // Holz blitzt nicht, Platin schon - und hat drei Wellen.
  expect(screen.queryByTestId("ceremony-hitflash")).toBeNull();
  expect(Haptics.impactAsync).not.toHaveBeenCalled();
  await act(async () => { jest.advanceTimersByTime(impactAt("wood")); });
  expect(Haptics.impactAsync).toHaveBeenCalledWith("light");
  await wood.rendered.unmount();

  await show({ tiers: [tier("p", "platinum", 6, "match")] });
  expect(screen.getAllByTestId("ceremony-ring")).toHaveLength(3);
  expect(screen.getByTestId("ceremony-hitflash")).toBeTruthy();
  expect(screen.getByTestId("ceremony-badge").props.accessibilityLabel).toBe("Stufe p");
});

test("ein Erfolg: Stufe nur als Material, Name, Beschreibung, „Wofür“ und Punkte; Überspringen schließt einmal", async () => {
  const { onClose } = await show({ tiers: [tier("a", "gold", 5, "match", { description: "Gewinne fünf Turniere.", reason_text: "Fünfter Sieg beim Winter-Cup." })] });
  expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("Neue Stufe · Gold");
  expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Stufe a");
  expect(screen.getByTestId("ceremony-description")).toHaveTextContent("Gewinne fünf Turniere.");
  expect(screen.getByTestId("ceremony-why")).toHaveTextContent("Fünfter Sieg beim Winter-Cup.");
  expect(screen.getByTestId("ceremony-points")).toHaveTextContent("+50 Punkte");
  expect(screen.getByTestId("achievement-unlock-close")).toHaveTextContent("Überspringen");
  expect(screen.getByTestId("ceremony-continue")).toHaveTextContent("Fertig");
  await fireEvent.press(screen.getByTestId("achievement-unlock-close"));
  await fireEvent.press(screen.getByTestId("ceremony-continue"));
  expect(onClose).toHaveBeenCalledTimes(1);
});

test("ohne „Wofür“ vom Server entfällt die Zeile still", async () => {
  await show({ tiers: [tier("a", "silver", 4, "match")] });
  expect(screen.queryByTestId("ceremony-why")).toBeNull();
});

test("Klang je Material und Sonderablauf beim Öffnen; der Schalter merkt „aus“ und spielt beim Einschalten zur Probe", async () => {
  const { plan } = await show({ tiers: [tier("d", "diamond", 7, "match")] });
  expect(mockPlay).toHaveBeenCalledWith({ material: "diamond", special: "diamond" }, { user: null });
  await fireEvent.press(screen.getByTestId("achievement-unlock-mute"));
  expect(mockWriteMuted).toHaveBeenLastCalledWith(true);
  expect(screen.getByTestId("achievement-unlock-mute").props.accessibilityLabel).toBe("Ton einschalten");
  await fireEvent.press(screen.getByTestId("achievement-unlock-mute"));
  expect(mockWriteMuted).toHaveBeenLastCalledWith(false);
  expect(mockPlay).toHaveBeenLastCalledWith(plan.sound, { user: null, force: true });
});

test("Legendär: Banner rollen ab, die Medaille schlägt ein, Teilen; kürzer als früher (7 s)", async () => {
  const { plan } = await show({ tiers: [tier("l", "legendary", 8, "special", { award_id: "aw-1", name: "Gamers Heaven I" })] });
  expect(plan.duration).toBe(7000);
  expect(screen.getByTestId("ceremony-legendary-banner")).toBeTruthy();
  expect(screen.getByTestId("ceremony-banner-l")).toBeTruthy();
  expect(screen.getByTestId("ceremony-banner-r")).toBeTruthy();
  expect(screen.getByTestId("ceremony-slam")).toBeTruthy();
  expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("Legendär");
  expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Gamers Heaven I");
  await fireEvent.press(screen.getByTestId("ceremony-share"));
  expect(mockShare).toHaveBeenCalledWith({ awardId: "aw-1", name: "Gamers Heaven I", materialName: "Legendär" });
});

test("Geheim kommt aus dem Rauch, Diamant mit Prisma, Kategorie mit Vitrine und Farbflut", async () => {
  const hidden = await show({ tiers: [tier("h", "hidden", 9, "hidden")] });
  expect(screen.getByTestId("ceremony-reveal")).toBeTruthy();
  expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("Geheimnis gelüftet");
  await hidden.rendered.unmount();

  const diamond = await show({ tiers: [tier("d", "diamond", 7, "match")] });
  expect(screen.getByTestId("ceremony-prism")).toBeTruthy();
  await diamond.rendered.unmount();

  await show({ tiers: [tier("c", "gold", 5, "season")], context: { categoryCompleted: "season" } });
  expect(screen.getByTestId("ceremony-vitrine")).toBeTruthy();
  expect(screen.getByTestId("ceremony-flood")).toBeTruthy();
  expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("Kategorie abgeschlossen");
});

test("Gruppe abgeschlossen: Sockel mit allen sieben Stufen; erster Erfolg: Erklärung und Weg zu den Erfolgen", async () => {
  const group = await show({ tiers: [tier("g", "diamond", 7, "match", { group_name: "Spielmacher", group_code: "matches_played", art: "crossed-swords" })], context: { groupCompleted: "matches_played" } });
  const pedestal = screen.getByTestId("ceremony-pedestal");
  for (const m of ["wood", "iron", "bronze", "silver", "gold", "platinum", "diamond"]) expect(within(pedestal).getByTestId(`ceremony-pedestal-${m}`)).toBeTruthy();
  expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("Spielmacher vollständig");
  await group.rendered.unmount();

  const first = await show({ tiers: [tier("f", "wood", 1, "match")], context: { firstEver: true } });
  expect(screen.getByTestId("ceremony-first-text")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("ceremony-showcase-link"));
  expect(first.onClose).toHaveBeenCalled();
  // Das eigene Profil liegt seit Mein Bereich (#2059) über dem Tab.
  expect(mockNavigate).toHaveBeenCalledWith("OwnProfile", { tab: "achievements" });
});

test("Sammel-Verleihung ab zwei: alle Medaillen mit Stufe und „Wofür“, bleibt offen, bis man tippt", async () => {
  const plan = planCeremony({ tiers: [tier("a", "gold", 5, "match", { reason_text: "Fünf Siege." }), tier("b", "silver", 4, "team"), tier("c", "wood", 1, "season")] })!;
  const onClose = jest.fn();
  await render(<Ceremony plan={plan} onClose={onClose} />);
  expect(screen.getByTestId("ceremony-overview")).toBeTruthy();
  expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("Neue Erfolge");
  expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("3 neue Erfolge");
  expect(screen.getByTestId("ceremony-points")).toHaveTextContent("+100 Punkte");
  expect(within(screen.getByTestId("ceremony-item-a")).getByText("Gold")).toBeTruthy();
  expect(within(screen.getByTestId("ceremony-item-a")).getByTestId("ceremony-item-why")).toHaveTextContent("Fünf Siege.");
  // Auch nach langer Zeit noch offen - sie schließt nicht von selbst.
  await act(async () => { jest.advanceTimersByTime(60000); });
  expect(onClose).not.toHaveBeenCalled();
  expect(screen.getByTestId("ceremony-continue")).toHaveTextContent("Fertig");
});

test("„Einzeln ansehen“: je Erfolg ein Auftritt mit Zähler, blättert von selbst weiter, „Alle überspringen“, der letzte wartet", async () => {
  const plan = planCeremony({ tiers: [tier("a", "gold", 5, "match"), tier("l", "legendary", 8, "special"), tier("c", "wood", 1, "season")] })!;
  const onClose = jest.fn();
  await render(<Ceremony plan={plan} onClose={onClose} />);
  await fireEvent.press(screen.getByTestId("ceremony-one-by-one"));
  expect(screen.getByTestId("ceremony-counter")).toHaveTextContent("1 von 3");
  expect(screen.getByTestId("ceremony-slam")).toBeTruthy();
  expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Stufe l");
  expect(screen.getByTestId("achievement-unlock-close")).toHaveTextContent("Alle überspringen");
  expect(screen.getByTestId("ceremony-continue")).toHaveTextContent("Nächster Erfolg", { exact: false });
  // Jeder Erfolg klingt mit seinem Material.
  expect(mockPlay).toHaveBeenCalledWith({ material: "legendary", special: "legendary" }, { user: null });
  await act(async () => { jest.advanceTimersByTime(plan.items[0].duration); });
  expect(screen.getByTestId("ceremony-counter")).toHaveTextContent("2 von 3");
  expect(screen.getByTestId("ceremony-impact")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("ceremony-continue"));
  expect(screen.getByTestId("ceremony-counter")).toHaveTextContent("3 von 3");
  expect(screen.getByTestId("ceremony-continue")).toHaveTextContent("Fertig");
  await act(async () => { jest.advanceTimersByTime(60000); });
  expect(onClose).not.toHaveBeenCalled();
  await fireEvent.press(screen.getByTestId("achievement-unlock-close"));
  expect(onClose).toHaveBeenCalledTimes(1);
});

test("Timer und Tippen im selben Moment blättern nie über den letzten Erfolg hinaus (Review #2742)", async () => {
  const plan = planCeremony({ tiers: [tier("a", "gold", 5, "match"), tier("b", "silver", 4, "team"), tier("c", "wood", 1, "season")] })!;
  await render(<Ceremony plan={plan} onClose={jest.fn()} />);
  await fireEvent.press(screen.getByTestId("ceremony-one-by-one"));
  await fireEvent.press(screen.getByTestId("ceremony-continue"));
  expect(screen.getByTestId("ceremony-counter")).toHaveTextContent("2 von 3");
  // Der Timer blättert weiter, und im selben Moment tippt jemand auf „Nächster Erfolg“ (noch der alte Stand).
  const button = screen.getByTestId("ceremony-continue");
  await act(async () => {
    jest.advanceTimersByTime(plan.items[1].duration);
    void fireEvent.press(button);
  });
  expect(screen.getByTestId("ceremony-counter")).toHaveTextContent("3 von 3");
  expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Stufe c");
});

test("im Hintergrund läuft keine Zeit: Weiterblättern und Schließen warten, bis die App wieder vorne ist (Review #2742)", async () => {
  const plan = planCeremony({ tiers: [tier("a", "gold", 5, "match")] })!;
  const onClose = jest.fn();
  await act(async () => { appActiveStore.set(false); });
  await render(<Ceremony plan={plan} onClose={onClose} />);
  await act(async () => { jest.advanceTimersByTime(plan.duration * 3); });
  expect(onClose).not.toHaveBeenCalled();
  await act(async () => { appActiveStore.set(true); });
  await act(async () => { jest.advanceTimersByTime(plan.duration); });
  expect(onClose).toHaveBeenCalledTimes(1);
});

test("Sammel-Verleihung mit Level-Aufstieg: „Weiter“ führt zum Aufstieg, der wartet - „Alle überspringen“ schließt", async () => {
  const plan = planCeremony({ tiers: [tier("a", "gold", 5, "match"), tier("b", "silver", 4, "team")], levelUp: { level: 7, previous: 6, title: "Fährte" } })!;
  const onClose = jest.fn();
  await render(<Ceremony plan={plan} onClose={onClose} />);
  expect(screen.getByTestId("ceremony-continue")).toHaveTextContent("Weiter", { exact: false });
  await fireEvent.press(screen.getByTestId("ceremony-continue"));
  expect(screen.getByTestId("ceremony-levelup")).toBeTruthy();
  expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Fährte");
  expect(screen.getByTestId("achievement-unlock-close")).toHaveTextContent("Alle überspringen");
  await act(async () => { jest.advanceTimersByTime(60000); });
  expect(onClose).not.toHaveBeenCalled();
  await fireEvent.press(screen.getByTestId("achievement-unlock-close"));
  expect(onClose).toHaveBeenCalledTimes(1);
});

test("in der Sammel-Verleihung liest der Vorleser den Namen nur einmal - die Medaille in der Karte ist Schmuck", async () => {
  await show({ tiers: [tier("a", "gold", 5, "match"), tier("b", "silver", 4, "team")] });
  const card = screen.getByTestId("ceremony-item-a");
  expect(within(card).queryByLabelText("Stufe a")).toBeNull();
  expect(within(card).getByText("Stufe a")).toBeTruthy();
});

test("der Wirt: zweimal schnell schließen bei zwei wartenden Paketen überspringt das zweite nicht", async () => {
  const queue = createCeremonyQueue({ now: () => 0 });
  await render(<CeremonyHost queue={queue} />);
  await act(async () => {
    queue.enqueue({ id: "one", tiers: [tier("a", "gold", 5, "match")] });
    queue.enqueue({ id: "two", tiers: [tier("b", "silver", 4, "match")] });
  });
  const skip = screen.getByTestId("achievement-unlock-close");
  // Derselbe (alte) Knopf zweimal - das zweite Tippen trifft die schon geschlossene Verleihung.
  await fireEvent.press(skip);
  await fireEvent.press(skip);
  expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Stufe b");
});

test("Bewegung reduzieren: die Medaille blendet nur ein, keine Teilchen, kein Prisma, keine Banner", async () => {
  await show({ tiers: [tier("d", "diamond", 7, "fastlap")] }, { reduced: true });
  expect(screen.getByTestId("ceremony-still")).toBeTruthy();
  expect(screen.queryByTestId("ceremony-impact")).toBeNull();
  expect(screen.queryByTestId("ceremony-ring")).toBeNull();
  expect(screen.queryByTestId("ceremony-particles")).toBeNull();
  expect(screen.queryByTestId("ceremony-prism")).toBeNull();
  await act(async () => { jest.advanceTimersByTime(3000); });
  expect(screen.queryByTestId("medal-burst-layer")).toBeNull();
});

test("Bewegung reduzieren bei Legendär: keine Banner, der Text steht sofort", async () => {
  await show({ tiers: [tier("l", "legendary", 8, "special")] }, { reduced: true });
  expect(screen.queryByTestId("ceremony-legendary-banner")).toBeNull();
  expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Stufe l");
});

test("Löwen-Rang (#1456): Rangwechsel - alter Rahmen blitzt weg, großer Moment, Haptik im Takt, Titel", async () => {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const Haptics = require("expo-haptics");
  Haptics.impactAsync.mockClear();
  Haptics.notificationAsync.mockClear();
  await show({ tiers: [], levelUp: { level: 10, previous: 9, title: "Rudel", titleChanged: true, prestige: 2, prestigeGained: false } });
  expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Level 10 erreicht");
  expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("Neuer Rang: Rudel");
  expect(screen.getByTestId("loewen-ascent-rank", HIDDEN)).toBeTruthy();
  expect(screen.getByTestId("loewen-ascent-old", HIDDEN)).toBeTruthy();
  expect(screen.getByTestId("loewen-ascent-burst", HIDDEN)).toBeTruthy();
  // Der Rahmen übernimmt das Glitzern - kein zweites Partikelfeld, keine Material-Haptik beim Öffnen.
  expect(screen.queryByTestId("ceremony-particles")).toBeNull();
  expect(Haptics.impactAsync).not.toHaveBeenCalled();
  expect(screen.getByTestId("ceremony-title-banner")).toHaveTextContent("Neuer Titel: Rudel");
  expect(screen.queryByTestId("ceremony-prestige-stars")).toBeNull();
  await act(async () => { jest.advanceTimersByTime(1100); });
  expect(Haptics.notificationAsync).toHaveBeenCalledWith("success");
  expect(Haptics.impactAsync).toHaveBeenCalledWith("heavy");
});

test("Löwen-Rang (#1456): Vorleser hören den neuen Rang, beim Level im Rang keine Extra-Ansage", async () => {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const { AccessibilityInfo } = require("react-native");
  const announce = jest.spyOn(AccessibilityInfo, "announceForAccessibility").mockImplementation(() => {});
  const { rendered } = await show({ tiers: [], levelUp: { level: 25, previous: 24, title: "Goldmähne" } });
  expect(announce).toHaveBeenCalledWith("Level 25 erreicht. Neuer Rang: Goldmähne");
  await rendered.unmount();
  announce.mockClear();
  await show({ tiers: [], levelUp: { level: 27, previous: 26, title: "Goldmähne" } });
  expect(announce).not.toHaveBeenCalled();
  announce.mockRestore();
});

test("Löwen-Rang (#1456): Level im Rang - die neuen Rauten springen, kleiner Moment", async () => {
  await show({ tiers: [], levelUp: { level: 13, previous: 11, title: "Rudel" } });
  expect(screen.getByTestId("loewen-ascent-level", HIDDEN)).toBeTruthy();
  expect(screen.queryByTestId("loewen-ascent-old", HIDDEN)).toBeNull();
  expect(screen.getByTestId("loewen-ascent-burst", HIDDEN)).toBeTruthy();
  expect(screen.getAllByTestId("loewen-rang-pip-pop", HIDDEN)).toHaveLength(2);
  expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("Level-Aufstieg");
});

test("Löwen-Rang (#1456): Bewegung reduzieren - nur Aus- und Einblenden, keine Teilchen, keine springenden Rauten", async () => {
  await show({ tiers: [], levelUp: { level: 25, previous: 24, title: "Goldmähne", titleChanged: true } }, { reduced: true });
  expect(screen.getByTestId("loewen-ascent-rank", HIDDEN)).toBeTruthy();
  expect(screen.getByTestId("loewen-ascent-old", HIDDEN)).toBeTruthy();
  expect(screen.queryByTestId("loewen-ascent-burst", HIDDEN)).toBeNull();
  expect(screen.queryAllByTestId("loewen-rang-pip-pop", HIDDEN)).toHaveLength(0);
  expect(screen.queryByTestId("ceremony-particles")).toBeNull();
});

test("Prestige: von 60 auf 1, die Überschrift nennt das Prestige und die Sterne fallen ein", async () => {
  await show({ tiers: [], levelUp: { level: 1, previous: 60, title: "Jungtier", titleChanged: true, prestige: 2, prestigeGained: true } });
  expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Prestige");
  expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("2. Stern · Neustart bei Level 1");
  await act(async () => { jest.advanceTimersByTime(950); });
  expect(screen.getByTestId("ceremony-level-number")).toHaveTextContent("1");
  expect(screen.getByTestId("ceremony-prestige-stars").props.accessibilityLabel).toBe("Prestige 2");
  // Level-Zeremonien glitzern wie im Web.
  expect(screen.getByTestId("ceremony-particles")).toBeTruthy();
});

test("ein Level-up hinter Erfolgen bekommt nach den Abzeichen seine eigene Phase", async () => {
  const plan = planCeremony({ tiers: [tier("a", "gold", 5, "match")], levelUp: { level: 7, previous: 6, title: "Fährte" } })!;
  const onClose = jest.fn();
  await render(<Ceremony plan={plan} onClose={onClose} />);
  await act(async () => { jest.advanceTimersByTime(plan.duration); });
  expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("Level 7 erreicht");
  expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Fährte");
  expect(onClose).not.toHaveBeenCalled();
  await act(async () => { jest.advanceTimersByTime(6000); });
  expect(onClose).toHaveBeenCalledTimes(1);
});


test("Nachgeholte Erfolge: eigene Überschrift, der Name des Erfolgs steht darunter", async () => {
  await show({ tiers: [tier("a", "iron", 2, "match")], context: { catchUp: true, heading: "Während du weg warst!", sub: "Nachgeholte Erfolge" } });
  expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Während du weg warst!");
  expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("Nachgeholte Erfolge");
  expect(screen.getByTestId("ceremony-name")).toHaveTextContent("Stufe a");
});

test("der Wirt zeigt die Warteschlange der Reihe nach", async () => {
  const queue = createCeremonyQueue({ now: () => 0 });
  await render(<CeremonyHost queue={queue} />);
  expect(screen.queryByTestId("achievement-unlock-overlay")).toBeNull();
  await act(async () => { queue.enqueue({ id: "one", tiers: [tier("a", "gold", 5, "match")] }); });
  expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Stufe a");
  await act(async () => { queue.enqueue({ tiers: [], levelUp: { level: 3, previous: 2 } }); });
  await fireEvent.press(screen.getByTestId("achievement-unlock-close"));
  expect(screen.queryByTestId("achievement-unlock-overlay")).toBeNull();
});

test("Partikel: Konfetti fällt von oben, Flammen steigen, ein Ausbruch fliegt rund nach außen, alles verblasst", () => {
  let seed = 1;
  const rng = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  const confetti = spawnParticles({ kind: "confetti", count: 10, width: 400, height: 800, rng });
  expect(confetti.every((p) => p.y < 0 && p.vy > 0)).toBe(true);
  const flames = spawnParticles({ kind: "flame", count: 10, width: 400, height: 800, rng, origin: { x: 200, y: 300 } });
  const before = flames.map((p) => p.vy);
  stepParticles(flames, 0.1, 400, 800);
  expect(flames.every((p, i) => p.vy < before[i])).toBe(true);
  // Ausbruch einer Medaille: Konfetti fällt dann nicht von oben, sondern platzt aus der Mitte - doppelte Reichweite schneller.
  const burst = spawnParticles({ kind: "confetti", count: 8, width: 400, height: 800, rng, origin: { x: 200, y: 300 }, burst: 1 });
  expect(burst.every((p) => Math.hypot(p.x - 200, p.y - 300) <= 31)).toBe(true);
  const far = spawnParticles({ kind: "glint", count: 8, rng: () => 0.5, origin: { x: 0, y: 0 }, burst: 2 });
  const near = spawnParticles({ kind: "glint", count: 8, rng: () => 0.5, origin: { x: 0, y: 0 }, burst: 1 });
  expect(Math.hypot(far[0].vx, far[0].vy)).toBeCloseTo(2 * Math.hypot(near[0].vx, near[0].vy));
  const one = spawnParticles({ kind: "glint", count: 1, rng })[0];
  expect(particleOpacity(one)).toBe(1);
  for (let i = 0; i < 100; i += 1) stepParticles([one], 0.05, 400, 800);
  expect(particleOpacity(one)).toBe(0);
});
