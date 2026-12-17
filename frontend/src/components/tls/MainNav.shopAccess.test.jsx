import { act, render, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Nächtliche Abnahme rot (#3138): auf jeder Seite stand „404 GET /api/shop/cart“ in der Konsole, weil der Warenkorb im
// Kopf auch ohne Shop-Zugang gefragt hat. Seit #3134 sagt das Menü (`/api/nav`, Feld `shop`), ob er fragen darf. Diese
// Tests halten die Verbindung Menü → Warenkorb fest: bricht sie, kommt die 404 in jeder Abnahme-Spec zurück.

const navAnswers = [];
vi.mock("@/lib/api", () => ({ api: { get: vi.fn(async () => navAnswers.shift()()) } }));
const reloads = [];
vi.mock("@/hooks/useApiInvalidation", () => ({
  useApiInvalidation: (callback, resources) => { reloads.push({ callback, resources }); },
}));

const { MainNav } = await import("./MainNav");
const { currentShopAccess, publishShopAccess } = await import("@/lib/shopCart");

const ITEMS = [{ to: "/", label: "Home", order: 0 }];

function answer(data) {
  navAnswers.push(async () => ({ data }));
}

function renderNav() {
  window.localStorage.clear();
  return render(<MemoryRouter><MainNav /></MemoryRouter>);
}

beforeEach(() => {
  navAnswers.length = 0;
  reloads.length = 0;
  publishShopAccess(null);
});

test("Menü sagt „kein Shop“: der Warenkorb darf nicht fragen (#3138)", async () => {
  answer({ items: ITEMS, shop: false });
  renderNav();
  await waitFor(() => expect(currentShopAccess()).toBe(false));
});

test("Menü sagt „Shop“: der Warenkorb darf fragen", async () => {
  answer({ items: ITEMS, shop: true });
  renderNav();
  await waitFor(() => expect(currentShopAccess()).toBe(true));
});

test("nach dem Anmelden fragt das Menü neu und gibt den Zugang frei", async () => {
  answer({ items: ITEMS, shop: false });
  renderNav();
  await waitFor(() => expect(currentShopAccess()).toBe(false));
  const reload = reloads.find(({ resources }) => resources.includes("auth"));
  expect(reload).toBeTruthy();
  answer({ items: ITEMS, shop: true });
  await act(() => reload.callback());
  expect(currentShopAccess()).toBe(true);
});

test("Menü nicht erreichbar: der Warenkorb fragt wie früher selbst", async () => {
  navAnswers.push(async () => { throw new Error("offline"); });
  renderNav();
  await waitFor(() => expect(currentShopAccess()).toBe(true));
});
