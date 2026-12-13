import { act, render, waitFor } from "@testing-library/react";

// Erfolge als Zeremonie: beim ersten Besuch nichts (nur der Merker), beim nächsten die nachgeholten - und sobald der
// Server meldet, dass er gerade Stufen vergeben hat (#678, Saison-Signale), genau diese sofort, nie doppelt.

const apiMock = { get: vi.fn() };
const authState = { user: { id: "anna" } };
const ceremonies = [];
const keepaliveMock = vi.fn(() => Promise.resolve());
vi.mock("@/lib/api", () => ({ api: apiMock, keepaliveRequest: (...args) => keepaliveMock(...args) }));
vi.mock("@/context/AuthContext", () => ({ useAuth: () => authState }));
vi.mock("@/components/achievements/ceremony/queue", () => ({
  enqueueCeremony: (tiers, context, options) => {
    ceremonies.push({ codes: tiers.map((tier) => tier.code), context, options });
  },
}));

const { AWARDED_EVENT, AchievementCatchUp, earnedTiers, recountSeenKey, recountTiers } = await import("./AchievementCatchUp");

function tier(code, earnedAt, extra = {}) {
  return { code, name: code, material: "bronze", earned: Boolean(earnedAt), earned_at: earnedAt, ...extra };
}

function groups(...tiers) {
  return [
    { code: "bats", name: "Fledermausflüsterer", category: "community", tiers },
    { code: "late", name: "Zu spät", category: "negative", is_negative: true, tiers: [tier("late_1", "2026-10-30T20:00:00Z")] },
  ];
}

beforeEach(() => {
  localStorage.clear();
  ceremonies.length = 0;
  apiMock.get.mockReset();
  authState.user = { id: "anna" };
});

async function settle() {
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 20));
  });
}

test("erreichte Stufen: die neueste zuerst, ohne Negatives, Stilles und Unerreichtes", () => {
  const list = earnedTiers(groups(tier("bats_1", "2026-10-28T10:00:00Z"), tier("bats_2", "2026-10-30T10:00:00Z"), tier("bats_3", null), tier("bats_s", "2026-10-31T10:00:00Z", { silent: true })));
  expect(list.map((t) => t.code)).toEqual(["bats_2", "bats_1"]);
  expect(list[0]).toMatchObject({ group_code: "bats", group_name: "Fledermausflüsterer", category: "community" });
  expect(earnedTiers()).toEqual([]);
});

test("erster Besuch: nur der Merker; beim nächsten Besuch die nachgeholten Stufen mit „Während du weg warst!“", async () => {
  apiMock.get.mockResolvedValue({ data: { groups: groups(tier("bats_1", "2026-10-28T10:00:00Z")) } });
  const first = render(<AchievementCatchUp />);
  await settle();
  expect(ceremonies).toEqual([]);
  expect(localStorage.getItem("tls_ach_seen:anna")).toBeTruthy();
  first.unmount();
  localStorage.setItem("tls_ach_seen:anna", "2026-10-29T00:00:00Z");
  apiMock.get.mockResolvedValue({ data: { groups: groups(tier("bats_1", "2026-10-28T10:00:00Z"), tier("bats_2", "2026-10-30T10:00:00Z")) } });
  render(<AchievementCatchUp />);
  await waitFor(() => expect(ceremonies).toHaveLength(1));
  expect(ceremonies[0].codes).toEqual(["bats_2"]);
  expect(ceremonies[0].context).toMatchObject({ catchUp: true, heading: "Während du weg warst!" });
  // Der Merker rückt erst vor, wenn die Zeremonie gezeigt wurde.
  expect(localStorage.getItem("tls_ach_seen:anna")).toBe("2026-10-29T00:00:00Z");
  ceremonies[0].options.onDone();
  expect(localStorage.getItem("tls_ach_seen:anna")).not.toBe("2026-10-29T00:00:00Z");
  // Auch im Rückfall ohne Server-Stand geht „gesehen“ an den Server (#2450), sonst käme sie auf einem anderen Gerät noch einmal.
  expect(keepaliveMock).toHaveBeenCalledWith("POST", "/achievements/me/ceremony/seen", { codes: ["bats_2"] });
});

test("gerade vergeben: die neuesten Stufen nach der Zahl des Servers, sofort und nie doppelt - auch ohne Merker und bei falscher Uhr", async () => {
  apiMock.get.mockResolvedValue({ data: { groups: groups(tier("bats_1", "2026-10-28T10:00:00Z")) } });
  render(<AchievementCatchUp />);
  await settle();
  // Der Katalog einmal (dazu fragt die Seite den Zeremonie-Stand am Server, #2450).
  expect(apiMock.get.mock.calls.filter(([url]) => url === "/achievements/me")).toHaveLength(1);
  // Die Uhr des Geräts geht vor: der Merker liegt nach dem Zeitpunkt der Vergabe - die Zahl des Servers zählt trotzdem.
  localStorage.setItem("tls_ach_seen:anna", "2026-12-31T00:00:00Z");
  apiMock.get.mockResolvedValue({ data: { groups: groups(tier("bats_1", "2026-10-28T10:00:00Z"), tier("bats_2", "2026-10-30T19:00:05Z")) } });
  window.dispatchEvent(new CustomEvent(AWARDED_EVENT, { detail: { count: 1, source: "signal" } }));
  await waitFor(() => expect(ceremonies).toHaveLength(1));
  expect(ceremonies[0].codes).toEqual(["bats_2"]);
  expect(ceremonies[0].context.catchUp).toBeUndefined();
  // Dieselbe Stufe noch einmal gemeldet: keine zweite Feier.
  window.dispatchEvent(new CustomEvent(AWARDED_EVENT, { detail: { count: 1 } }));
  await settle();
  expect(ceremonies).toHaveLength(1);
  // Ohne Zahl oder mit null passiert nichts - und es wird auch nichts geladen.
  const calls = apiMock.get.mock.calls.length;
  window.dispatchEvent(new CustomEvent(AWARDED_EVENT, { detail: { count: 0 } }));
  window.dispatchEvent(new CustomEvent(AWARDED_EVENT));
  await settle();
  expect(apiMock.get.mock.calls.length).toBe(calls);
});

// Neuberechnung (#2340): nachgerechnete Stufen feiert keine Einzel-Zeremonie, sondern nach dem Abschluss EINE
// Sammel-Zeremonie je Person - danach gelten sie als gesehen.
const recounted = () => groups(
  tier("bats_1", "2026-10-28T10:00:00Z"),
  tier("bats_2", "2026-11-11T03:00:00Z", { recount: true }),
  tier("bats_3", "2026-11-12T03:00:00Z", { recount: true }),
);

test("nachgerechnete Stufen zählen nicht als einzelne Erfolge, sondern für sich", () => {
  expect(earnedTiers(recounted()).map((t) => t.code)).toEqual(["bats_1"]);
  expect(recountTiers(recounted()).map((t) => t.code)).toEqual(["bats_3", "bats_2"]);
});

test("nach dem Abschluss eine Sammel-Zeremonie mit allen nachgerechneten Stufen - einmal", async () => {
  localStorage.setItem("tls_ach_seen:anna", "2026-10-29T00:00:00Z");
  apiMock.get.mockResolvedValue({ data: { groups: recounted(), recount: { marker: "2340", finished: true } } });
  const first = render(<AchievementCatchUp />);
  await waitFor(() => expect(ceremonies).toHaveLength(1));
  expect(ceremonies[0].codes).toEqual(["bats_3", "bats_2"]);
  expect(ceremonies[0].context).toEqual({ recount: true });
  await settle();
  // Keine Einzel-Zeremonie für die nachgerechneten, obwohl sie nach dem Merker vergeben wurden.
  expect(ceremonies).toHaveLength(1);
  expect(localStorage.getItem(recountSeenKey("anna", "2340"))).toBeNull();
  ceremonies[0].options.onDone();
  expect(localStorage.getItem(recountSeenKey("anna", "2340"))).toBeTruthy();
  first.unmount();

  render(<AchievementCatchUp />);
  await settle();
  expect(ceremonies).toHaveLength(1);
});

test("solange die Neuberechnung läuft, feiert niemand die nachgerechneten Stufen", async () => {
  localStorage.setItem("tls_ach_seen:anna", "2026-10-29T00:00:00Z");
  apiMock.get.mockResolvedValue({ data: { groups: recounted(), recount: { marker: "2340", finished: false } } });
  render(<AchievementCatchUp />);
  await settle();
  expect(ceremonies).toEqual([]);
  expect(localStorage.getItem(recountSeenKey("anna", "2340"))).toBeNull();
});

test("ohne nachgerechnete Stufen: nichts zu feiern, der Merker steht trotzdem", async () => {
  localStorage.setItem("tls_ach_seen:anna", "2026-10-29T00:00:00Z");
  apiMock.get.mockResolvedValue({ data: { groups: groups(tier("bats_1", "2026-10-28T10:00:00Z")), recount: { marker: "2340", finished: true } } });
  render(<AchievementCatchUp />);
  await settle();
  expect(ceremonies).toEqual([]);
  expect(localStorage.getItem(recountSeenKey("anna", "2340"))).toBeTruthy();
});

test("ohne Anmeldung hört niemand zu; ein Fehler beim Laden bleibt still", async () => {
  authState.user = null;
  const view = render(<AchievementCatchUp />);
  window.dispatchEvent(new CustomEvent(AWARDED_EVENT, { detail: { count: 1 } }));
  await settle();
  expect(apiMock.get).not.toHaveBeenCalled();
  view.unmount();
  authState.user = { id: "ben" };
  apiMock.get.mockRejectedValue(new Error("Netz weg"));
  render(<AchievementCatchUp />);
  window.dispatchEvent(new CustomEvent(AWARDED_EVENT, { detail: { count: 1 } }));
  await settle();
  expect(ceremonies).toEqual([]);
});

// #1804: Der Katalog (/achievements/me) ist mehrere hundert KiB groß. Beim Laden fragt die Seite erst den kleinen
// Zeremonie-Stand - ist dort nichts offen, bleibt der Katalog ungeladen.
function serverState(state) {
  apiMock.post = vi.fn(async () => ({ data: state }));
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/achievements/me/ceremony") return { data: state };
    if (url === "/achievements/me") return { data: { groups: groups(tier("bats_1", "2026-10-28T10:00:00Z"), tier("bats_2", "2026-10-30T10:00:00Z")) } };
    throw new Error(`unerwartet: ${url}`);
  });
}

function catalogCalls() {
  return apiMock.get.mock.calls.filter(([url]) => url === "/achievements/me").length;
}

test("nichts offen am Server: der Katalog wird beim Laden nicht geholt (#1804)", async () => {
  authState.user = { id: "lea" };
  serverState({ since: "2026-10-01T00:00:00Z", unseen: [], recount_seen: [], recount: null, level: null });
  render(<AchievementCatchUp />);
  await settle();
  expect(apiMock.get).toHaveBeenCalledWith("/achievements/me/ceremony");
  expect(catalogCalls()).toBe(0);
  expect(ceremonies).toEqual([]);
  expect(localStorage.getItem("tls_ach_seen:lea")).toBeTruthy();
});

test("eine ungesehene Stufe am Server: der Katalog kommt und die Zeremonie läuft wie bisher (#1804)", async () => {
  authState.user = { id: "mia" };
  serverState({ since: "2026-10-01T00:00:00Z", unseen: ["bats_2"], recount_seen: [], recount: null, level: null });
  render(<AchievementCatchUp />);
  await waitFor(() => expect(ceremonies).toHaveLength(1));
  expect(catalogCalls()).toBe(1);
  expect(ceremonies[0].codes).toEqual(["bats_2"]);
});

test("abgeschlossene Neuberechnung, noch nicht gefeiert: der Katalog kommt (#1804)", async () => {
  authState.user = { id: "noa" };
  serverState({ since: "2026-10-01T00:00:00Z", unseen: [], recount_seen: [], recount: { marker: "r1", finished: true }, level: null });
  render(<AchievementCatchUp />);
  await settle();
  expect(catalogCalls()).toBe(1);
});

test("Neuberechnung schon gefeiert oder noch nicht fertig: kein Katalog (#1804)", async () => {
  authState.user = { id: "ole" };
  serverState({ since: "2026-10-01T00:00:00Z", unseen: [], recount_seen: ["r1"], recount: { marker: "r1", finished: true }, level: null });
  const first = render(<AchievementCatchUp />);
  await settle();
  first.unmount();
  authState.user = { id: "pia" };
  serverState({ since: "2026-10-01T00:00:00Z", unseen: [], recount_seen: [], recount: { marker: "r2", finished: false }, level: null });
  render(<AchievementCatchUp />);
  await settle();
  expect(catalogCalls()).toBe(0);
});

test("älterer Server ohne Stand der Neuberechnung: der Katalog kommt wie bisher (#1804)", async () => {
  authState.user = { id: "rio" };
  serverState({ since: "2026-10-01T00:00:00Z", unseen: [], recount_seen: [], level: null });
  render(<AchievementCatchUp />);
  await settle();
  expect(catalogCalls()).toBe(1);
});
