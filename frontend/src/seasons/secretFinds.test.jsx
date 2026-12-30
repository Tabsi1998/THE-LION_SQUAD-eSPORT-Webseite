import { act, fireEvent, render } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";

// Geheime Erfolge (#615): Konami, Löwenbändiger, Verlaufen und Entdecker waren im Katalog, aber nie zu schaffen - kein
// Teil der Website hat ihr Signal gemeldet. Hier melden sie sich.

const recordSignal = vi.fn(() => true);
vi.mock("./signals", () => ({ recordSignal: (...args) => recordSignal(...args) }));

const { EXPLORER_AREAS, EXPLORER_KEY, KONAMI, SecretFinds, countLogoClick, explorerArea, konamiStep, noteExplorerVisit, noteLostLion } = await import("./secretFinds");

beforeEach(() => {
  recordSignal.mockClear();
  localStorage.clear();
});

test("die Konami-Folge wird Schritt für Schritt erkannt - ein drittes „hoch“ fängt nicht von vorn an", () => {
  let position = 0;
  for (const key of ["ArrowUp", "ArrowUp", "ArrowUp", ...KONAMI.slice(2)]) position = konamiStep(position, key);
  expect(position).toBe(KONAMI.length);
  expect(konamiStep(5, "x")).toBe(0);
  expect(konamiStep(5, "ArrowUp")).toBe(1);
  expect(konamiStep(8, "B")).toBe(9);
});

function Nav({ to }) {
  const navigate = useNavigate();
  return <button type="button" data-testid="go" onClick={() => navigate(to)}>weiter</button>;
}

test("SecretFinds meldet Konami nach der ganzen Folge, nie aus einem Eingabefeld", () => {
  const { getByTestId } = render(
    <MemoryRouter initialEntries={["/admin"]}>
      <SecretFinds />
      <input data-testid="feld" />
    </MemoryRouter>,
  );
  const typed = ["ArrowUp", "ArrowUp", "ArrowDown", "ArrowDown", "ArrowLeft", "ArrowRight", "ArrowLeft", "ArrowRight", "b", "a"];
  typed.forEach((key) => fireEvent.keyDown(getByTestId("feld"), { key }));
  expect(recordSignal).not.toHaveBeenCalledWith("key_sequence");
  typed.forEach((key) => fireEvent.keyDown(window, { key }));
  expect(recordSignal).toHaveBeenCalledWith("key_sequence");
});

test("Entdecker: erst wenn jeder Bereich besucht ist, meldet der Besuch das Signal", () => {
  const store = new Map();
  const storage = { getItem: (key) => store.get(key) ?? null, setItem: (key, value) => store.set(key, value) };
  EXPLORER_AREAS.slice(0, -1).forEach((area) => expect(noteExplorerVisit(`${area}${area === "/" ? "" : "/unterseite"}`, { storage })).toBe(false));
  expect(recordSignal).not.toHaveBeenCalled();
  expect(noteExplorerVisit("/admin/users", { storage })).toBe(false);
  expect(noteExplorerVisit(EXPLORER_AREAS.at(-1), { storage })).toBe(true);
  expect(recordSignal).toHaveBeenCalledWith("explorer_done", expect.any(Object));
  expect(JSON.parse(store.get(EXPLORER_KEY))).toHaveLength(EXPLORER_AREAS.length);
});

test("Bereiche: Startseite nur genau, sonst samt Unterseiten - Fremdes zählt nicht", () => {
  expect(explorerArea("/")).toBe("/");
  expect(explorerArea("/news/ein-beitrag")).toBe("/news");
  expect(explorerArea("/newsletter")).toBeNull();
  expect(explorerArea("/seasons/2026")).toBe("/seasons");
  expect(explorerArea("/admin")).toBeNull();
  // Die Liga steht im Menü unter eSports - sie gehört dazu, samt Seasons und Spieltagen.
  expect(explorerArea("/liga")).toBe("/liga");
  expect(explorerArea("/liga/rudel-liga/season-1")).toBe("/liga");
  expect(explorerArea("/ligaxyz")).toBeNull();
});

test("SecretFinds merkt sich besuchte Bereiche beim Seitenwechsel", async () => {
  const { getByTestId } = render(
    <MemoryRouter initialEntries={["/news"]}>
      <SecretFinds />
      <Routes><Route path="*" element={<Nav to="/events/abc" />} /></Routes>
    </MemoryRouter>,
  );
  await act(async () => { fireEvent.click(getByTestId("go")); });
  expect(JSON.parse(localStorage.getItem(EXPLORER_KEY))).toEqual(["/news", "/events"]);
});

test("Logo und 404-Löwe melden ihr Signal", () => {
  countLogoClick();
  expect(recordSignal).toHaveBeenLastCalledWith("logo_clicks", { onceIf: false });
  noteLostLion();
  expect(recordSignal).toHaveBeenLastCalledWith("lost_404");
});
