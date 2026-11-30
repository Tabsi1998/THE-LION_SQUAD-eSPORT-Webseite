import * as SecureStore from "expo-secure-store";
import { markPlacementShown, placementFor, placementSeenKey, placementShown, resetPlacementSession } from "./placementMoment";
import { createCeremonyQueue } from "../achievements/ceremony/queue";

// Sieger-Moment (#1180) in der App: Platz 1 bis 3 nach „Ergebnisse veröffentlicht“, einmal je Gerät; in der Warteschlange
// vor einem wartenden Erfolg, nie mit ihm verschmolzen.

const T = { id: "t-1", slug: "fc-cup", title: "FC 26 Cup", status: "results_published", team_mode: "solo" };
const ROWS = [
  { registration_id: "r1", display_name: "Neonfalke", rank: 1 },
  { registration_id: "r2", display_name: "Kiwikomet", rank: 2 },
  { registration_id: "r3", display_name: "Turbotina", rank: 3 },
  { registration_id: "r4", display_name: "Vierter", rank: 4 },
];

beforeEach(async () => {
  resetPlacementSession();
  for (const id of ["t-1:r1", "t-1:r2", "t-1:r3", "t-1:team-9"]) await SecureStore.deleteItemAsync(placementSeenKey({ key: id }));
});

test("Platz 1, 2 und 3 - Gold, Silber, Bronze; Platz 4 bekommt keinen Moment", () => {
  expect(placementFor(T, ROWS, ["r1"])).toMatchObject({ rank: 1, metal: "gold", title: "Champion", label: "Platz 1", name: "Neonfalke", team: false, key: "t-1:r1", tournamentSlug: "fc-cup" });
  expect(placementFor(T, ROWS, ["r2"])).toMatchObject({ rank: 2, metal: "silver", title: "Zweiter Platz" });
  expect(placementFor(T, ROWS, ["r3"])).toMatchObject({ rank: 3, metal: "bronze", title: "Dritter Platz" });
  expect(placementFor(T, ROWS, ["r4"])).toBeNull();
  expect(placementFor(T, ROWS, [])).toBeNull();
});

test("erst mit veröffentlichten Ergebnissen - „Beendet“ oder „Live“ zählt nicht", () => {
  expect(placementFor({ ...T, status: "completed" }, ROWS, ["r1"])).toBeNull();
  expect(placementFor({ ...T, status: "live" }, ROWS, ["r1"])).toBeNull();
  expect(placementFor({ ...T, status: "archived" }, ROWS, ["r1"])?.rank).toBe(1);
  expect(placementFor(null, ROWS, ["r1"])).toBeNull();
});

test("eigene Zeile über `is_mine` vom Server; mehrere eigene Anmeldungen: der beste Platz", () => {
  expect(placementFor(T, ROWS.map((row) => ({ ...row, is_mine: row.registration_id === "r2" })))).toMatchObject({ rank: 2 });
  expect(placementFor(T, ROWS, ["r3", "r1"])?.rank).toBe(1);
});

test("Team: mit Teamnamen und Hinweis „mit deinem Team“ - jedes Mitglied über die Anmeldung des Teams", () => {
  const team = { ...T, team_mode: "team" };
  expect(placementFor(team, [{ registration_id: "team-9", display_name: "Rudel Rot", team_id: "tm-1", rank: 1 }], ["team-9"])).toMatchObject({ team: true, name: "Rudel Rot" });
});

test("Gruppentabellen vergeben keinen Turnierplatz", () => {
  expect(placementFor(T, [{ group: { id: "A" }, standings: [{ registration_id: "r1", rank: 1 }] }], ["r1"])).toBeNull();
});

test("einmal je Gerät: nach dem Merken gilt er als gezeigt - auch nach einem Neustart", async () => {
  const placement = placementFor(T, ROWS, ["r1"])!;
  expect(await placementShown(placement)).toBe(false);
  await markPlacementShown(placement);
  expect(await placementShown(placement)).toBe(true);
  resetPlacementSession();
  expect(await placementShown(placement)).toBe(true);
  // Ein anderer Platz (anderes Turnier oder andere Anmeldung) ist ein eigener Moment.
  expect(await placementShown(placementFor(T, ROWS, ["r2"]))).toBe(false);
});

test("ohne lesbaren Speicher lieber nie als bei jedem Öffnen", async () => {
  (SecureStore.getItemAsync as jest.Mock).mockRejectedValueOnce(new Error("gesperrt"));
  expect(await placementShown(placementFor(T, ROWS, ["r1"]))).toBe(true);
  expect(await placementShown(null)).toBe(true);
});

test("der Merker ist ein gültiger Schlüssel für den sicheren Speicher", () => {
  expect(placementSeenKey({ key: "t-1:r/1 ä" })).toMatch(/^[A-Za-z0-9._-]+$/);
});

test("Warteschlange: der Platz steht vor einem wartenden Erfolg, wird nie mit ihm verschmolzen, ein Level hängt sich nicht an", () => {
  let clock = 0;
  const queue = createCeremonyQueue({ now: () => clock });
  const tier = { code: "champion", name: "Champion", material: "gold" } as never;
  // Läuft schon ein Erfolg, wartet der nächste Erfolg …
  queue.enqueue({ tiers: [{ code: "first", name: "Erster", material: "bronze" } as never] });
  clock = 5000;
  queue.enqueue({ tiers: [tier] });
  // … und der Platz kommt vor ihn.
  const placement = placementFor(T, ROWS, ["r1"])!;
  queue.enqueue({ placement });
  expect(queue.getPendingCount()).toBe(2);
  queue.advance();
  expect(queue.getCurrent()?.placement?.key).toBe("t-1:r1");
  // Ein Erfolg gleich danach verschmilzt nicht mit dem Platz; ein Level-up hängt sich nicht an den Platz.
  queue.enqueue({ levelUp: { level: 5 } });
  expect(queue.getCurrent()?.levelUp).toBeNull();
  queue.advance();
  expect(queue.getCurrent()?.tiers.map((row) => row.code)).toEqual(["champion"]);
});

test("Warteschlange: ohne laufende Zeremonie kommt der Platz sofort", () => {
  const queue = createCeremonyQueue();
  queue.enqueue({ placement: placementFor(T, ROWS, ["r2"])! });
  expect(queue.getCurrent()?.placement?.rank).toBe(2);
  queue.advance();
  expect(queue.getCurrent()).toBeNull();
});
