import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router-dom";
import { addRecentSearch, clearRecentSearches, loadRecentSearches } from "@/lib/recentSearches";

// Die Suche im Kopf (#1145): wie in der App ab zwei Buchstaben und nach Art gruppiert - neu sind die letzten fünf Suchen,
// im Browser gemerkt, einzeln oder alle löschbar; Abmelden löscht sie (AuthContext.logout).

const apiMock = { get: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, resolveMediaUrl: (value) => value || "" }));

const { GlobalSearch, OPEN_SEARCH_EVENT, isTyping, loadSearchDialog, opensSearch } = await import("./GlobalSearch");
const { groupResults } = await import("./GlobalSearchDialog");

// Der Dialog lädt erst beim ersten Öffnen (#2650) - hier vorab, wie nach dem Zeigen auf die Lupe: Er steht sofort.
// Den Platzhalter davor prüft GlobalSearch.lazy.test.jsx.
beforeAll(() => loadSearchDialog());

// Treffer-Wörter stehen in eigenen Elementen (fett) - gesucht wird darum über den ganzen Text eines Treffers.
function queryOption(text) {
  return screen.queryAllByRole("option").find((option) => option.textContent.includes(text)) || null;
}

async function findOption(text) {
  let found = null;
  await waitFor(() => {
    found = queryOption(text);
    expect(found).not.toBeNull();
  });
  return found;
}

function renderSearch() {
  return render(
    <MemoryRouter>
      <GlobalSearch />
    </MemoryRouter>
  );
}

beforeEach(() => {
  clearRecentSearches();
  apiMock.get.mockReset();
  apiMock.get.mockResolvedValue({ data: { items: [
    { kind: "tournament", title: "Rocket League 2v2", url: "/tournaments/rl-2v2" },
    { kind: "team", title: "Lions Rocket", url: "/teams/t-rocket" },
  ] } });
});

test("ein Treffer merkt sich die Suche; beim nächsten Öffnen steht sie oben", async () => {
  const view = renderSearch();
  fireEvent.click(screen.getByTestId("global-search-open"));
  fireEvent.change(screen.getByTestId("global-search-input"), { target: { value: "rock" } });
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/search", expect.objectContaining({ params: { q: "rock", limit: 5 } })));
  fireEvent.click(await findOption("Lions Rocket"));
  expect(loadRecentSearches()).toEqual(["rock"]);
  view.unmount();

  renderSearch();
  fireEvent.click(screen.getByTestId("global-search-open"));
  expect(screen.getByTestId("global-search-recent")).toHaveTextContent("rock");
  fireEvent.click(screen.getByTestId("global-search-recent-rock"));
  expect(screen.getByTestId("global-search-input")).toHaveValue("rock");
});

// 404-Seite (#3018): ihr Knopf „Suchen“ öffnet dieselbe Suche über ein Ereignis am Fenster.
test("das Ereignis zum Öffnen öffnet die Suche", async () => {
  renderSearch();
  expect(screen.queryByTestId("global-search-input")).toBeNull();
  act(() => { window.dispatchEvent(new Event(OPEN_SEARCH_EVENT)); });
  expect(await screen.findByTestId("global-search-input")).toBeInTheDocument();
});

test("letzte Suchen lassen sich einzeln und alle löschen", () => {
  window.localStorage.setItem("tls-recent-searches", JSON.stringify(["rock", "fc 26"]));
  renderSearch();
  fireEvent.click(screen.getByTestId("global-search-open"));
  fireEvent.click(screen.getByTestId("global-search-recent-remove-rock"));
  expect(screen.queryByTestId("global-search-recent-rock")).toBeNull();
  expect(loadRecentSearches()).toEqual(["fc 26"]);
  fireEvent.click(screen.getByTestId("global-search-recent-clear"));
  expect(screen.queryByTestId("global-search-recent")).toBeNull();
  expect(loadRecentSearches()).toEqual([]);
});

test("höchstens fünf, die neueste oben, doppelte fallen weg", () => {
  let list = [];
  for (const query of ["a1", "b2", "c3", "d4", "e5", "f6", "B2", " x "]) list = addRecentSearch(list, query);
  expect(list).toEqual(["B2", "f6", "e5", "d4", "c3"]);
});

// Verspätete Antworten (#985): nur die Antwort auf den aktuellen Begriff zählt - nach einem Begriffwechsel, Leeren oder
// Schließen verfällt eine alte Antwort; Laden und Fehler gehören nur zur aktiven Suche.
function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

function hit(title) {
  return { data: { items: [{ kind: "team", title, url: `/teams/${title}` }] } };
}

test("Suche A langsam, B schnell: die spätere Antwort für A ändert B nicht", async () => {
  const slowA = deferred();
  apiMock.get.mockImplementation((_url, { params }) => (params.q === "lio" ? slowA.promise : Promise.resolve(hit("Lions Rocket"))));
  renderSearch();
  fireEvent.click(screen.getByTestId("global-search-open"));
  const input = screen.getByTestId("global-search-input");
  fireEvent.change(input, { target: { value: "lio" } });
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/search", expect.objectContaining({ params: { q: "lio", limit: 5 } })));
  fireEvent.change(input, { target: { value: "lions" } });
  expect(await findOption("Lions Rocket")).toBeInTheDocument();
  await act(async () => slowA.resolve(hit("Liona Alt")));
  expect(queryOption("Liona Alt")).toBeNull();
  expect(queryOption("Lions Rocket")).toBeInTheDocument();
});

test("ein verspäteter Fehler der alten Suche zeigt keinen Fehler bei der neuen", async () => {
  const slowA = deferred();
  apiMock.get.mockImplementation((_url, { params }) => (params.q === "lio" ? slowA.promise : Promise.resolve(hit("Lions Rocket"))));
  renderSearch();
  fireEvent.click(screen.getByTestId("global-search-open"));
  const input = screen.getByTestId("global-search-input");
  fireEvent.change(input, { target: { value: "lio" } });
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledTimes(1));
  fireEvent.change(input, { target: { value: "lions" } });
  expect(await findOption("Lions Rocket")).toBeInTheDocument();
  await act(async () => slowA.reject(new Error("Network Error")));
  expect(screen.queryByText("Suche ist gerade nicht erreichbar.")).toBeNull();
});

test("Leeren und Schließen: eine alte Antwort zeigt danach keine Treffer", async () => {
  const slow = deferred();
  apiMock.get.mockImplementation(() => slow.promise);
  renderSearch();
  fireEvent.click(screen.getByTestId("global-search-open"));
  const input = screen.getByTestId("global-search-input");
  fireEvent.change(input, { target: { value: "lions" } });
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledTimes(1));
  fireEvent.change(input, { target: { value: "" } });
  await act(async () => slow.resolve(hit("Lions Rocket")));
  expect(queryOption("Lions Rocket")).toBeNull();
  expect(screen.queryByText("Suche läuft...")).toBeNull();
});

test("ein Fehler der aktiven Suche sagt das, mit „Nochmal versuchen“", async () => {
  apiMock.get.mockRejectedValueOnce(new Error("Network Error")).mockResolvedValueOnce(hit("Lions Rocket"));
  renderSearch();
  fireEvent.click(screen.getByTestId("global-search-open"));
  fireEvent.change(screen.getByTestId("global-search-input"), { target: { value: "lions" } });
  expect(await screen.findByText("Suche ist gerade nicht erreichbar.")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: /Nochmal versuchen/ }));
  expect(await findOption("Lions Rocket")).toBeInTheDocument();
});

// Tastatur (#937): Enter öffnet, der Fokus startet im Suchfeld, Tab bleibt in der Suche, Escape schließt und gibt den
// Fokus an die Lupe zurück. Der Klick daneben ist nur für die Maus und steht nicht im Fokusbaum.
test("per Tastatur: Enter öffnet, Fokus im Suchfeld, Tab bleibt drin, Escape schließt mit Fokus auf der Lupe", async () => {
  const user = userEvent.setup();
  renderSearch();
  const opener = screen.getByTestId("global-search-open");
  opener.focus();
  await user.keyboard("{Enter}");
  const dialog = screen.getByRole("dialog", { name: "Website durchsuchen" });
  expect(screen.getByRole("combobox", { name: "Suchbegriff" })).toHaveFocus();
  for (let i = 0; i < 12; i += 1) {
    await user.tab();
    expect(dialog).toContainElement(document.activeElement);
  }
  await user.keyboard("{Escape}");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(opener).toHaveFocus();
});

test("der Hintergrund schließt per Klick, ist aber kein zweiter Schließen-Knopf", async () => {
  renderSearch();
  fireEvent.click(screen.getByTestId("global-search-open"));
  expect(screen.getAllByRole("button", { name: /schließen/i })).toHaveLength(1);
  expect(screen.getByTestId("global-search-backdrop")).toHaveAttribute("aria-hidden", "true");
  fireEvent.click(screen.getByTestId("global-search-backdrop"));
  expect(screen.queryByRole("dialog")).toBeNull();
});

// #1237: Seiten und Antworten, Treffer-Wörter fett, Strg+K und `/` von überall, Pfeiltasten wählen.

function Where() {
  const location = useLocation();
  return <output data-testid="where">{`${location.pathname}${location.hash}`}</output>;
}

function renderPage(extra = null) {
  return render(
    <MemoryRouter initialEntries={["/news"]}>
      {extra}
      <GlobalSearch />
      <Where />
    </MemoryRouter>
  );
}

const PAGE_HITS = { data: { items: [
  { kind: "page", title: "Vorstand & Statuten", url: "/board", subtitle: "Wer den Verein führt, Statuten als PDF" },
  { kind: "news", title: "Neue Statuten beschlossen", url: "/news/statuten", subtitle: "Verein" },
  { kind: "faq", title: "Wo finde ich Statuten und Protokolle?", url: "/faq#frage-vereinsdokumente", subtitle: "Im Mitgliederbereich." },
] } };

test("Strg+K, Cmd+K und / öffnen die Suche von überall", async () => {
  const user = userEvent.setup();
  renderPage();
  await user.keyboard("{Control>}k{/Control}");
  expect(screen.getByRole("dialog", { name: "Website durchsuchen" })).toBeInTheDocument();
  await user.keyboard("{Escape}");
  expect(screen.queryByRole("dialog")).toBeNull();
  await user.keyboard("{Meta>}k{/Meta}");
  expect(screen.getByRole("dialog")).toBeInTheDocument();
  await user.keyboard("{Escape}");
  await user.keyboard("/");
  expect(screen.getByRole("dialog")).toBeInTheDocument();
  // Der Schrägstrich, der die Suche öffnet, landet nicht im Suchfeld.
  await waitFor(() => expect(screen.getByRole("combobox", { name: "Suchbegriff" })).toHaveFocus());
  expect(screen.getByRole("combobox", { name: "Suchbegriff" })).toHaveValue("");
  await user.keyboard("a/b");
  expect(screen.getByRole("combobox", { name: "Suchbegriff" })).toHaveValue("a/b");
});

test("beim Tippen in einem Feld bleiben / und Strg+K beim Feld", async () => {
  const user = userEvent.setup();
  renderPage(<><input aria-label="Name" /><textarea aria-label="Text" /><div contentEditable aria-label="Editor" role="textbox" /></>);
  await user.click(screen.getByRole("textbox", { name: "Name" }));
  await user.keyboard("/{Control>}k{/Control}");
  expect(screen.getByRole("textbox", { name: "Name" })).toHaveValue("/");
  await user.click(screen.getByRole("textbox", { name: "Text" }));
  await user.keyboard("{Control>}k{/Control}/");
  expect(screen.getByRole("textbox", { name: "Text" })).toHaveValue("/");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(isTyping(screen.getByRole("textbox", { name: "Editor" }))).toBe(true);
  expect(isTyping(document.body)).toBe(false);
});

test("Kürzel-Regeln: keine Wiederholung, nicht mit Alt, nicht wenn schon verarbeitet", () => {
  expect(opensSearch({ key: "k", ctrlKey: true })).toBe(true);
  expect(opensSearch({ key: "K", metaKey: true })).toBe(true);
  expect(opensSearch({ key: "/", shiftKey: true })).toBe(true);
  expect(opensSearch({ key: "k" })).toBe(false);
  expect(opensSearch({ key: "/", ctrlKey: true })).toBe(false);
  expect(opensSearch({ key: "k", ctrlKey: true, altKey: true })).toBe(false);
  expect(opensSearch({ key: "k", ctrlKey: true, repeat: true })).toBe(false);
  expect(opensSearch({ key: "k", ctrlKey: true, defaultPrevented: true })).toBe(false);
  // Strg+Umschalt+K gehört dem Browser (Firefox: Konsole) - nicht abfangen.
  expect(opensSearch({ key: "K", ctrlKey: true, shiftKey: true })).toBe(false);
  expect(opensSearch({ key: "K", metaKey: true, shiftKey: true })).toBe(false);
});

test("ein anderes offenes Fenster bleibt vorne: Strg+K öffnet die Suche dann nicht", async () => {
  const user = userEvent.setup();
  renderPage(<div role="dialog" aria-modal="true" aria-label="Anderes Fenster"><button type="button">OK</button></div>);
  await user.keyboard("{Control>}k{/Control}");
  expect(screen.queryByRole("dialog", { name: "Website durchsuchen" })).toBeNull();
});

test("Gruppe „Seiten“ zuerst, „Antworten“ zuletzt, Treffer-Wörter fett", async () => {
  apiMock.get.mockResolvedValue(PAGE_HITS);
  renderPage();
  fireEvent.click(screen.getByTestId("global-search-open"));
  fireEvent.change(screen.getByTestId("global-search-input"), { target: { value: "statuten" } });
  const list = await screen.findByRole("listbox", { name: "Treffer" });
  const groups = Array.from(list.querySelectorAll('[role="group"]')).map((group) => group.getAttribute("aria-labelledby"));
  expect(groups).toEqual(["global-search-group-page", "global-search-group-news", "global-search-group-faq"]);
  expect(screen.getByRole("group", { name: "Seiten" })).toBeInTheDocument();
  expect(screen.getByRole("group", { name: "Antworten" })).toBeInTheDocument();
  const page = await findOption("Vorstand & Statuten");
  expect(Array.from(page.querySelectorAll("mark")).map((mark) => mark.textContent)).toEqual(["Statuten", "Statuten"]);
  expect(page).toHaveAttribute("aria-selected", "true");
});

test("Seiten und Antworten: fett nur am Wortanfang; Server-Treffer auch mitten im Wort", async () => {
  apiMock.get.mockResolvedValue({ data: { items: [
    { kind: "page", title: "Mitglied werden", url: "/membership/join", subtitle: "Mitgliedsbeitrag und Beitrag" },
    { kind: "news", title: "Neuer Mitgliedsbeitrag", url: "/news/beitrag" },
  ] } });
  renderPage();
  fireEvent.click(screen.getByTestId("global-search-open"));
  fireEvent.change(screen.getByTestId("global-search-input"), { target: { value: "beitrag" } });
  const page = await findOption("Mitglied werden");
  expect(Array.from(page.querySelectorAll("mark")).map((mark) => mark.textContent)).toEqual(["Beitrag"]);
  const news = await findOption("Neuer Mitgliedsbeitrag");
  expect(Array.from(news.querySelectorAll("mark")).map((mark) => mark.textContent)).toEqual(["beitrag"]);
});

test("Pfeiltasten wählen, Enter öffnet den gewählten Treffer und merkt sich die Suche", async () => {
  const user = userEvent.setup();
  apiMock.get.mockResolvedValue(PAGE_HITS);
  renderPage();
  await user.keyboard("{Control>}k{/Control}");
  const input = screen.getByRole("combobox", { name: "Suchbegriff" });
  await waitFor(() => expect(input).toHaveFocus());
  await user.keyboard("statuten");
  await screen.findByRole("listbox");
  const options = screen.getAllByRole("option");
  expect(input).toHaveAttribute("aria-expanded", "true");
  expect(input).toHaveAttribute("aria-activedescendant", options[0].id);
  await user.keyboard("{ArrowDown}");
  expect(input).toHaveAttribute("aria-activedescendant", options[1].id);
  expect(options[1]).toHaveAttribute("aria-selected", "true");
  await user.keyboard("{ArrowUp}{ArrowUp}");
  expect(input).toHaveAttribute("aria-activedescendant", options[options.length - 1].id);
  await user.keyboard("{ArrowDown}{Enter}");
  expect(screen.getByTestId("where")).toHaveTextContent("/board");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(loadRecentSearches()).toEqual(["statuten"]);
});

test("öffentliche Antworten der FAQ kommen dazu, doppelte zählen einmal", async () => {
  apiMock.get.mockResolvedValue({ data: { items: [] } });
  renderPage();
  fireEvent.click(screen.getByTestId("global-search-open"));
  fireEvent.change(screen.getByTestId("global-search-input"), { target: { value: "Activision" } });
  const answer = await findOption("Wo trage ich meine Activision-ID ein?");
  expect(answer).toHaveAttribute("href", "/faq#frage-activision-id");
  expect(screen.getByRole("group", { name: "Antworten" })).toBeInTheDocument();
});

test("groupResults: Seiten vorne, Antworten hinten und höchstens drei, doppelte fallen weg", () => {
  const faq = (id) => ({ kind: "faq", title: id, url: `/faq#frage-${id}` });
  const grouped = groupResults(
    [{ kind: "team", title: "T", url: "/teams/t" }, faq("a"), { kind: "page", title: "P", url: "/p" }],
    [faq("a"), faq("b"), faq("c"), faq("d")],
  );
  expect(grouped.map(([kind]) => kind)).toEqual(["page", "team", "faq"]);
  expect(grouped[2][1].map((item) => item.title)).toEqual(["a", "b", "c"]);
});
