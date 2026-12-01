import { act, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Vorladen der Suche nach einem Deploy (#2650, Review): Ist die Datei des Dialogs weg (Chunk 404), darf das Zeigen auf
// die Lupe, ihr Antippen oder ihr Fokus die Seite nicht neu laden - wer gerade ein Formular ausfüllt, verlöre die Eingabe.
// Erst das echte Öffnen geht über importWithReload (einmal neu laden, siehe lib/chunkReload).

const reloadImport = vi.hoisted(() => vi.fn((factory) => factory()));
vi.mock("@/lib/chunkReload", async (importOriginal) => ({ ...(await importOriginal()), importWithReload: reloadImport }));
const toastError = vi.hoisted(() => vi.fn());
vi.mock("sonner", () => ({ toast: { error: toastError } }));
vi.mock("@/lib/api", () => ({ api: { get: vi.fn() }, resolveMediaUrl: (value) => value || "" }));
vi.mock("./GlobalSearchDialog", () => {
  throw new TypeError("Failed to fetch dynamically imported module: https://lionsquad.at/assets/GlobalSearchDialog-abc123.js");
});

const { GlobalSearch } = await import("./GlobalSearch");

const settle = () => act(async () => { for (let i = 0; i < 5; i += 1) await new Promise((done) => setTimeout(done, 0)); });

test("Zeigen, Antippen und Fokus laden nur vor - ohne Neuladen; erst das Öffnen geht über importWithReload", async () => {
  render(<MemoryRouter><GlobalSearch /></MemoryRouter>);
  const opener = screen.getByTestId("global-search-open");
  fireEvent.pointerEnter(opener);
  fireEvent.pointerDown(opener);
  fireEvent.focus(opener);
  await settle();
  expect(reloadImport).not.toHaveBeenCalled();

  // Das Vorladen ist gescheitert - das Öffnen versucht es neu, jetzt mit dem einmaligen Neuladen.
  fireEvent.click(opener);
  await settle();
  expect(reloadImport).toHaveBeenCalledTimes(1);
  // Lädt der Dialog auch dann nicht (ohne Neuladen), geht das Fenster zu und ein Hinweis sagt es.
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(toastError).toHaveBeenCalledWith("Suche konnte nicht geladen werden – bitte erneut versuchen");
});
