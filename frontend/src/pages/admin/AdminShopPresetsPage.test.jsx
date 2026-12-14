import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";

// Positions-Vorgaben bearbeiten (#1708): Vorgaben je Art mit Mitte, Anker, Abstand und Breite in cm und Zoll, neue
// Vorgabe, Entfernen mit Hinweis auf betroffene Vorlagen, Regeln - gespeichert wird nur, was sich geändert hat, mit Grund.

const apiMock = { get: vi.fn(), post: vi.fn(), put: vi.fn() };
const toastMock = { success: vi.fn(), error: vi.fn(), warning: vi.fn() };
vi.mock("@/lib/api", () => ({
  api: apiMock,
  formatRequestError: (failure, fallback) => failure?.response?.data?.detail || fallback,
  resolveMediaUrl: (url) => `https://test.example${url}`,
}));
vi.mock("@/components/tls/AdminLayout", () => ({ AdminLayout: ({ children }) => <div>{children}</div> }));
vi.mock("sonner", () => ({ toast: toastMock }));

const { default: AdminShopPresetsPage } = await import("./AdminShopPresetsPage");

const CHEST = { key: "chest_right", label: "Brust rechts (vom Träger aus)", hint: "Hier sitzt der Löwe.", kind: "motif", families: ["front"],
  center_x: 0.27, anchor: "top", top_cm: 5, width_cm: 8.9 };
const BACK = { key: "back_large", label: "Rücken groß", hint: "", kind: "motif", families: ["back"], center_x: 0.5, anchor: "top", top_cm: 5, width_cm: 28 };
const OPPOSITE = { key: "text_opposite", label: "Brust gegenüber dem Motiv", hint: "", kind: "text", families: ["front"], center_x: 0.5, anchor: "top",
  top_cm: 0, follow: "opposite" };
const RULES = { safe_margin_cm: { front: 0, back: 0, sleeve: 0, label: 0, other: 0 }, min_dpi_ratio: 0.66, warn_dpi_ratio: 1, min_width_cm: 1 };
const SETS = [{ key: "jersey_chest", label: "Trikot Brust", families: ["front"], hint: "", layers: [{ kind: "motif", preset: "chest_right", width_cm: 8.9 }, { kind: "member_number", preset: "text_opposite" }] }];
const LABELS = {
  families: { front: "Vorderseite", back: "Rückseite", sleeve: "Ärmel", label: "Etikett", other: "Sonstige Fläche (Tasse, Tuch …)" },
  kinds: { motif: "Motiv", text: "Gamertag, Vereinsnummer oder fester Text" }, anchors: { top: "oben", middle: "mittig", bottom: "unten" },
  follows: { opposite: "gespiegelt zum ersten Motiv", below: "unter dem ersten Motiv", stack: "unter der Ebene davor (Abstand in cm)" },
  set_kinds: { motif: "Motiv", gamertag: "Gamertag", member_number: "Vereinsnummer", text: "Fester Text" },
};

function data(overrides = {}) {
  return { presets: [CHEST, BACK, OPPOSITE], rules: RULES, sets: SETS, defaults: [CHEST, BACK, OPPOSITE], default_sets: SETS, labels: LABELS,
    updated_at: null, is_default: true, ...overrides };
}

function show() {
  return render(<MemoryRouter initialEntries={["/admin/shop/vorgaben"]}><AdminShopPresetsPage /></MemoryRouter>);
}

beforeEach(() => {
  vi.clearAllMocks();
  apiMock.get.mockResolvedValue({ data: data() });
});

test("Vorgaben je Art mit Maßen in cm und Zoll; der Reiter Vorgaben ist aktiv", async () => {
  show();
  expect(await screen.findByTestId("shop-preset-chest_right")).toBeInTheDocument();
  expect(screen.getByTestId("shop-tab-vorgaben")).toHaveAttribute("aria-current", "page");
  expect(screen.getByTestId("shop-presets-state")).toHaveTextContent("Werksvorgaben");
  expect(screen.getByTestId("shop-preset-chest_right-center")).toHaveValue("27");
  expect(screen.getByTestId("shop-preset-chest_right-width")).toHaveValue("8,9");
  expect(screen.getByTestId("shop-preset-chest_right")).toHaveTextContent("3,5 Zoll");
  expect(screen.getByTestId("shop-preset-chest_right-key")).toBeDisabled();
  expect(screen.getByTestId("shop-preset-chest_right-used")).toHaveTextContent("„Trikot Brust“");
  // Ein Name „gegenüber dem Motiv“ hat keine eigene Lage - Mitte und Anker fehlen, die Skizze sagt es.
  expect(screen.queryByTestId("shop-preset-text_opposite-center")).not.toBeInTheDocument();
  expect(screen.getByTestId("shop-preset-text_opposite-sketch")).toHaveTextContent("folgt dem Motiv");
  expect(screen.getByTestId("shop-presets-submit")).toBeDisabled();
});

test("ändern, mit Grund speichern - nur die Vorgaben, die Regeln bleiben unberührt", async () => {
  const saved = data({ presets: [{ ...CHEST, top_cm: 6.5 }, BACK, OPPOSITE], is_default: false, updated_at: "2026-12-13T10:00:00+00:00" });
  apiMock.put.mockResolvedValue({ data: saved });
  const user = userEvent.setup();
  show();
  const top = await screen.findByTestId("shop-preset-chest_right-top");
  await user.clear(top);
  await user.type(top, "6,5");
  expect(screen.getByTestId("shop-preset-chest_right-reset")).toBeInTheDocument();
  await user.type(screen.getByTestId("shop-presets-reason"), "Löwe tiefer");
  await user.click(screen.getByTestId("shop-presets-submit"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledTimes(1));
  const [path, body] = apiMock.put.mock.calls[0];
  expect(path).toBe("/admin/shop/print-presets");
  expect(body.reason).toBe("Löwe tiefer");
  expect(body.presets[0]).toEqual({ ...CHEST, top_cm: 6.5 });
  expect(body).not.toHaveProperty("rules");
  expect(toastMock.success).toHaveBeenCalledWith("Positions-Vorgaben gespeichert.");
  expect(await screen.findByTestId("shop-presets-state")).toHaveTextContent("Zuletzt geändert");
  expect(screen.getByTestId("shop-presets-submit")).toBeDisabled();
});

test("ein Fehler steht am Feld und sperrt das Speichern; „Auf Standard“ holt die Werksvorgabe", async () => {
  const user = userEvent.setup();
  show();
  const center = await screen.findByTestId("shop-preset-chest_right-center");
  await user.clear(center);
  await user.type(center, "130");
  expect(screen.getByTestId("shop-preset-chest_right")).toHaveTextContent("Waagrechte Mitte (%): eine Zahl von 0 bis 100.");
  expect(screen.getByTestId("shop-presets-blocked")).toBeInTheDocument();
  expect(screen.getByTestId("shop-presets-submit")).toBeDisabled();
  await user.click(screen.getByTestId("shop-preset-chest_right-reset"));
  expect(screen.getByTestId("shop-preset-chest_right-center")).toHaveValue("27");
  expect(screen.getByTestId("shop-presets-submit")).toBeDisabled();
});

test("neue Vorgabe anlegen und eine benutzte entfernen - die betroffene Vorlage wird genannt", async () => {
  apiMock.put.mockResolvedValue({ data: data() });
  const user = userEvent.setup();
  show();
  await user.click(await screen.findByTestId("shop-presets-add-motif"));
  const label = screen.getByTestId("shop-preset-neu-3-label");
  expect(screen.getByTestId("shop-preset-neu-3-key")).toHaveValue("eigene_motiv_1");
  expect(screen.getByTestId("shop-presets-submit")).toBeDisabled();
  await user.type(label, "Ärmel klein");
  await user.click(screen.getByTestId("shop-preset-neu-3-family-front"));
  await user.click(screen.getByTestId("shop-preset-neu-3-family-sleeve"));
  await user.click(screen.getByTestId("shop-preset-chest_right-remove"));
  expect(screen.getByTestId("shop-presets-lost-sets")).toHaveTextContent("„Trikot Brust“");
  await user.click(screen.getByTestId("shop-presets-submit"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledTimes(1));
  const { presets } = apiMock.put.mock.calls[0][1];
  expect(presets.map((item) => item.key)).toEqual(["back_large", "text_opposite", "eigene_motiv_1"]);
  expect(presets[2]).toMatchObject({ label: "Ärmel klein", kind: "motif", families: ["sleeve"], center_x: 0.5, width_cm: 10 });
});

test("Regeln: Sicherheitsrand und Auflösung mit DPI-Hinweis - der Server lehnt ab, die Meldung bleibt stehen", async () => {
  apiMock.put.mockRejectedValue({ response: { data: { detail: "Sicherheitsrand Ärmel (cm): eine Zahl von 0 bis 10." } } });
  const user = userEvent.setup();
  show();
  const min = await screen.findByTestId("shop-presets-rules-min");
  expect(screen.getByTestId("shop-presets-rules")).toHaveTextContent("Bei 150 DPI: darunter 99 DPI abgelehnt.");
  await user.clear(min);
  await user.type(min, "120");
  expect(screen.getByTestId("shop-presets-rules")).toHaveTextContent("Mindest-Auflösung (%): eine Zahl von 30 bis 100.");
  await user.clear(min);
  await user.type(min, "50");
  await user.type(screen.getByTestId("shop-presets-rules-margin-sleeve"), ",5");
  await user.click(screen.getByTestId("shop-presets-submit"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledTimes(1));
  const body = apiMock.put.mock.calls[0][1];
  expect(body).not.toHaveProperty("presets");
  expect(body.rules).toEqual({ ...RULES, min_dpi_ratio: 0.5, safe_margin_cm: { ...RULES.safe_margin_cm, sleeve: 0.5 } });
  expect(await screen.findByTestId("shop-presets-server-error")).toHaveTextContent("Sicherheitsrand Ärmel");
});
