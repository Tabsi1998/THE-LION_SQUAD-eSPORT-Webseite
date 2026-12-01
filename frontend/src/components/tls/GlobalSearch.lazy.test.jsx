import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";

// Suchdialog erst beim Öffnen (#2650): Bis er geladen ist, steht derselbe Rahmen mit der Ruhe-Ansicht als Platzhalter;
// danach landet der Fokus im Suchfeld. Zeigen auf die Lupe lädt ihn vorab, Escape schließt auch den Platzhalter.

const apiMock = { get: vi.fn(async () => ({ data: { items: [] } })) };
vi.mock("@/lib/api", () => ({ api: apiMock, resolveMediaUrl: (value) => value || "" }));

const gate = vi.hoisted(() => {
  let open;
  const promise = new Promise((resolve) => { open = resolve; });
  return { promise, open, requested: 0 };
});
vi.mock("./GlobalSearchDialog", async (importOriginal) => {
  gate.requested += 1;
  await gate.promise;
  return importOriginal();
});

const { GlobalSearch } = await import("./GlobalSearch");

function renderSearch() {
  return render(<MemoryRouter><GlobalSearch /></MemoryRouter>);
}

test("erstes Öffnen: Platzhalter mit Ruhe-Ansicht, Escape schließt ihn; geladen steht der Fokus im Suchfeld", async () => {
  window.localStorage.setItem("tls-recent-searches", JSON.stringify(["rock"]));
  const user = userEvent.setup();
  render(<MemoryRouter><button type="button">Draußen</button><GlobalSearch /></MemoryRouter>);
  const outside = screen.getByRole("button", { name: "Draußen" });
  const opener = screen.getByTestId("global-search-open");
  // Noch nichts angefordert: Der Start lädt den Dialog nicht mit.
  expect(gate.requested).toBe(0);

  fireEvent.click(opener);
  const dialog = screen.getByRole("dialog", { name: "Website durchsuchen" });
  expect(dialog).toHaveAttribute("aria-busy", "true");
  // Schon der Platzhalter ist ein Fenster (Review #2650): Fokus im Suchfeld, der Hintergrund mit inert gesperrt.
  expect(screen.getByTestId("global-search-input-placeholder")).toHaveFocus();
  expect(outside.closest("[inert]")).not.toBeNull();
  expect(screen.getByTestId("global-search-input-placeholder")).toHaveAttribute("placeholder", "Seiten, Turniere, News, Spieler suchen");
  // Dieselbe Ruhe-Ansicht wie im fertigen Dialog - beim Laden springt nichts.
  expect(screen.getByTestId("global-search-recent")).toHaveTextContent("rock");
  expect(screen.getByRole("link", { name: "Turniere" })).toBeInTheDocument();
  expect(screen.queryByTestId("global-search-input")).toBeNull();

  await user.keyboard("{Escape}");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(outside.closest("[inert]")).toBeNull();

  await user.click(opener);
  expect(screen.getByTestId("global-search-input-placeholder")).toHaveFocus();
  expect(screen.getByTestId("global-search-input-placeholder")).toBeInTheDocument();
  // Während des Ladens getippt: nichts geht verloren, auch nicht `/` und die Rücktaste.
  await user.keyboard("rox{Backspace}c/");
  expect(screen.getByTestId("global-search-input-placeholder")).toHaveValue("roc/");
  await user.keyboard("{Backspace}");
  await act(async () => { gate.open(); });
  const input = await screen.findByTestId("global-search-input");
  await waitFor(() => expect(input).toHaveFocus());
  expect(input).toHaveValue("roc");
  expect(input.selectionStart).toBe(3);
  await user.keyboard("k");
  expect(input).toHaveValue("rock");
  await user.clear(input);
  expect(screen.getByRole("dialog")).not.toHaveAttribute("aria-busy");
  expect(screen.getByTestId("global-search-recent")).toHaveTextContent("rock");
  expect(gate.requested).toBe(1);

  await user.keyboard("{Escape}");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(opener).toHaveFocus();
  // Zweites Öffnen: sofort der fertige Dialog, kein Platzhalter mehr.
  fireEvent.click(opener);
  expect(screen.getByTestId("global-search-input")).toBeInTheDocument();
  expect(screen.queryByTestId("global-search-input-placeholder")).toBeNull();
});
