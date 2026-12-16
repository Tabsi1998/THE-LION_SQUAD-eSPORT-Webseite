import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";

// Turnier aus Vorlage (#1658): Vorlage wählen, nur Titel, Beginn, Ort und Anmeldeschluss eintragen, erst die Vorschau,
// dann als Entwurf anlegen. Eigene Vorlagen lassen sich umbenennen und entfernen; `?copy=` kopiert ein Turnier.

const apiMock = { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() };
const confirmMock = vi.fn(async () => true);
const promptMock = vi.fn(async () => null);
vi.mock("@/lib/api", () => ({ api: apiMock, formatApiError: (detail) => (typeof detail === "string" ? detail : ""), resolveMediaUrl: (v) => v || "" }));
vi.mock("@/components/tls/AdminLayout", () => ({ AdminLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => confirmMock, usePrompt: () => promptMock }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const { default: Page } = await import("./AdminTournamentFromTemplatePage");

const KART = {
  kind: "builtin", key: "mario-kart-serie", name: "Mario-Kart-Serie", summary: "Vorläufe zu viert", game_hint: "mario kart", needs_game: true,
  settings: { format: "ffa_custom_bracket", event_mode: "local", max_participants: 16 }, timing: { registration_closes_minutes: 1440 },
  stages: [{ number: 1, name: "Vorläufe bis Finale", stage_type: "ffa_custom_bracket", match_type: "ffa", settings: { match_size: 4, qualifiers_per_match: 2 } }],
};
const SAVED = {
  kind: "saved", id: "v1", name: "Mittwochs-Cup", source_title: "Cup März", game_name: "Rocket League", needs_game: false,
  settings: { format: "single_elim", game_id: "g1" }, timing: {}, stages: [],
};
const PREVIEW = {
  name: "Mario-Kart-Serie", game_name: "Mario Kart 8 Deluxe", event_title: null, stages: KART.stages,
  tournament: { title: "Kart-Abend", format: "ffa_custom_bracket", team_mode: "solo", min_participants: 4, max_participants: 16, best_of: 4,
    event_mode: "local", start_date: "2026-07-04T17:00:00Z", status: "draft" },
};

function setup({ url = "/admin/tournaments/from-template", saved = [SAVED] } = {}) {
  apiMock.get.mockImplementation(async (path) => {
    if (path === "/tournament-templates") return { data: { builtin: [KART], saved } };
    if (path === "/games") return { data: [{ id: "g1", name: "Rocket League" }, { id: "g2", name: "Mario Kart 8 Deluxe" }] };
    if (path.startsWith("/events")) return { data: [{ id: "e1", name: "Vereins-LAN" }] };
    if (path.startsWith("/tournaments/t9")) return { data: { id: "t9", title: "Herbst-Cup", format: "double_elim" } };
    if (path.startsWith("/tournaments?")) return { data: [{ id: "t9", title: "Herbst-Cup" }] };
    throw new Error(`unerwartet: ${path}`);
  });
  return render(
    <MemoryRouter initialEntries={[url]}>
      <Routes>
        <Route path="/admin/tournaments/from-template" element={<Page />} />
        <Route path="/admin/tournaments/:id" element={<div data-testid="edit-page">Bearbeiten</div>} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
});

test("Vorlage wählen, nur die Felder ausfüllen, die sich ändern, erst Vorschau, dann als Entwurf anlegen", async () => {
  apiMock.post.mockImplementation(async (path) => (path.endsWith("/preview") ? { data: PREVIEW } : { data: { id: "neu-1" } }));
  setup();
  fireEvent.click(await screen.findByTestId("template-choose-builtin:mario-kart-serie"));
  expect(screen.getByTestId("template-choose-builtin:mario-kart-serie")).toHaveAttribute("aria-pressed", "true");
  // Nur Titel, Spiel (die fertige Vorlage kennt keines - passend vorgeschlagen), Beginn, Anmeldeschluss, Ort, Event.
  await waitFor(() => expect(screen.getByTestId("template-game")).toHaveValue("g2"));
  expect(screen.queryByTestId("new-tr-format")).toBeNull();
  fireEvent.change(screen.getByTestId("template-title"), { target: { value: "Kart-Abend" } });
  fireEvent.change(screen.getByTestId("template-start"), { target: { value: "2026-07-04T19:00" } });

  fireEvent.click(screen.getByTestId("template-create"));
  await screen.findByTestId("template-preview-Spiel");
  expect(apiMock.post).toHaveBeenCalledTimes(1);
  expect(apiMock.post).toHaveBeenCalledWith("/tournament-templates/preview", {
    source: { kind: "builtin", key: "mario-kart-serie" },
    answers: { title: "Kart-Abend", start_date: "2026-07-04T17:00:00.000Z", game_id: "g2" },
  });
  expect(screen.getByTestId("template-preview-Status")).toHaveTextContent("Entwurf");
  expect(screen.getByTestId("template-preview-stages")).toHaveTextContent("Vorläufe bis Finale");

  fireEvent.click(screen.getByTestId("template-create"));
  expect(await screen.findByTestId("edit-page")).toBeInTheDocument();
  expect(apiMock.post).toHaveBeenLastCalledWith("/tournament-templates/create", expect.objectContaining({ source: { kind: "builtin", key: "mario-kart-serie" } }));
});

test("ohne Titel geht nichts zum Server, eine Änderung verwirft die Vorschau", async () => {
  apiMock.post.mockResolvedValue({ data: PREVIEW });
  setup();
  fireEvent.click(await screen.findByTestId("template-choose-saved:v1"));
  expect(screen.queryByTestId("template-game")).toBeNull();
  fireEvent.click(screen.getByTestId("template-preview-button"));
  expect(await screen.findByTestId("template-problem")).toHaveTextContent("Titel");
  expect(apiMock.post).not.toHaveBeenCalled();

  fireEvent.change(screen.getByTestId("template-title"), { target: { value: "Cup April" } });
  fireEvent.click(screen.getByTestId("template-preview-button"));
  await screen.findByTestId("template-preview-Spiel");
  fireEvent.change(screen.getByTestId("template-location"), { target: { value: "Vereinslokal" } });
  expect(screen.queryByTestId("template-preview-Spiel")).toBeNull();
});

test("eigene Vorlagen umbenennen und entfernen", async () => {
  apiMock.delete.mockResolvedValue({ data: { ok: true } });
  apiMock.patch.mockResolvedValue({ data: {} });
  setup();
  fireEvent.click(await screen.findByTestId("template-rename-v1"));
  const options = promptMock.mock.calls[0][0];
  expect(options.defaultValue).toBe("Mittwochs-Cup");
  expect(await options.submit(" Donnerstags-Cup ")).toBe("");
  expect(apiMock.patch).toHaveBeenCalledWith("/tournament-templates/v1", { name: "Donnerstags-Cup" });

  fireEvent.click(screen.getByTestId("template-remove-v1"));
  await waitFor(() => expect(apiMock.delete).toHaveBeenCalledWith("/tournament-templates/v1"));
  expect(confirmMock.mock.calls[0][0].tone).toBe("danger");
});

test("ohne eigene Vorlagen ein Hinweis, wie man eine speichert", async () => {
  setup({ saved: [] });
  expect(await screen.findByTestId("template-saved-empty")).toHaveTextContent("Als Vorlage speichern");
});

test("?copy= wählt das Turnier als Quelle und übernimmt den Titel zum Ändern", async () => {
  apiMock.post.mockResolvedValue({ data: PREVIEW });
  setup({ url: "/admin/tournaments/from-template?copy=t9" });
  expect(await screen.findByTestId("template-choose-tournament:t9")).toHaveAttribute("aria-pressed", "true");
  await waitFor(() => expect(screen.getByTestId("template-title")).toHaveValue("Herbst-Cup"));
  // Für später unter einem Namen speichern.
  apiMock.post.mockResolvedValueOnce({ data: {} });
  fireEvent.click(screen.getByTestId("template-save-copy"));
  const options = promptMock.mock.calls[0][0];
  expect(options.defaultValue).toBe("Herbst-Cup");
  expect(await options.submit(" Herbst-Standard ")).toBe("");
  expect(apiMock.post).toHaveBeenCalledWith("/tournament-templates", { tournament_id: "t9", name: "Herbst-Standard" });
  fireEvent.change(screen.getByTestId("template-event"), { target: { value: "e1" } });
  fireEvent.click(screen.getByTestId("template-create"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/tournament-templates/preview", {
    source: { kind: "tournament", key: "t9" }, answers: { title: "Herbst-Cup", event_id: "e1" },
  }));
});

test("ein bestehendes Turnier lässt sich auch auf der Seite als Quelle wählen (Tablet ohne Knopf in der Liste)", async () => {
  setup();
  const select = await screen.findByTestId("template-copy-select");
  await waitFor(() => expect(select).toHaveTextContent("Herbst-Cup"));
  fireEvent.change(select, { target: { value: "t9" } });
  expect(await screen.findByTestId("template-choose-tournament:t9")).toHaveAttribute("aria-pressed", "true");
});
