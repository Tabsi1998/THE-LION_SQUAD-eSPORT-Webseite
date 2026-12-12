import { fireEvent, render, screen, waitFor } from "@testing-library/react";

// News-Entwurf auf Knopfdruck (#1668): nur für die Redaktion, erst nach dem Abschluss; der Klick öffnet den Entwurf im
// Editor - den neuen oder den vorhandenen (nie einen zweiten).

const apiMock = { get: vi.fn(), post: vi.fn() };
const navigateMock = vi.fn();
const toastMock = { success: vi.fn(), error: vi.fn() };
vi.mock("@/lib/api", () => ({
  api: apiMock,
  resolveMediaUrl: (url) => url,
  formatRequestError: (error, fallback) => error?.response?.data?.detail || fallback,
}));
vi.mock("react-router-dom", () => ({ useNavigate: () => navigateMock }));
vi.mock("sonner", () => ({ toast: toastMock }));

const { NewsDraftButton } = await import("./NewsDraftButton");

beforeEach(() => {
  apiMock.get.mockReset().mockResolvedValue({ data: { state: "none" } });
  apiMock.post.mockReset();
  navigateMock.mockReset();
  toastMock.success.mockReset();
  toastMock.error.mockReset();
});

test("ohne Recht der Redaktion oder vor dem Abschluss gibt es keinen Knopf", () => {
  const { rerender } = render(<NewsDraftButton kind="tournament" id="t-1" finished allowed={false} />);
  expect(screen.queryByTestId("news-draft-button")).toBeNull();
  rerender(<NewsDraftButton kind="tournament" id="t-1" finished={false} allowed />);
  expect(screen.queryByTestId("news-draft-button")).toBeNull();
  expect(apiMock.get).not.toHaveBeenCalled();
});

test("ein vorhandener Entwurf heißt „öffnen“", async () => {
  apiMock.get.mockResolvedValue({ data: { state: "edited", news_id: "n-1" } });
  render(<NewsDraftButton kind="series" id="s 1" finished allowed />);
  await waitFor(() => expect(screen.getByTestId("news-draft-button").textContent).toBe("News-Entwurf öffnen"));
  expect(apiMock.get).toHaveBeenCalledWith("/admin/news-drafts/series/s%201");
});

test("der Klick legt an bzw. frischt auf und öffnet den Editor", async () => {
  apiMock.post.mockResolvedValue({ data: { news_id: "n-7", state: "created" } });
  render(<NewsDraftButton kind="fastlap" id="f-1" finished allowed />);
  await waitFor(() => expect(screen.getByTestId("news-draft-button").textContent).toBe("News-Entwurf erstellen"));
  fireEvent.click(screen.getByTestId("news-draft-button"));
  await waitFor(() => expect(navigateMock).toHaveBeenCalledWith("/admin/news/n-7"));
  expect(apiMock.post).toHaveBeenCalledWith("/admin/news-drafts", { kind: "fastlap", id: "f-1" });
  expect(toastMock.success.mock.calls[0][0]).toMatch(/selbst veröffentlichen/);
});

test("eine Ablehnung des Servers steht als Meldung da, ohne Sprung", async () => {
  apiMock.post.mockRejectedValue({ response: { data: { detail: "Den News-Entwurf gibt es, sobald das Turnier beendet ist." } } });
  render(<NewsDraftButton kind="tournament" id="t-1" finished allowed />);
  fireEvent.click(screen.getByTestId("news-draft-button"));
  await waitFor(() => expect(toastMock.error).toHaveBeenCalledWith("Den News-Entwurf gibt es, sobald das Turnier beendet ist."));
  expect(navigateMock).not.toHaveBeenCalled();
});

test("Serie: eigene Auszeichnungen im Dialog - die gemerkten stehen schon drin, leere Zeilen fallen weg", async () => {
  apiMock.get.mockImplementation((url) => Promise.resolve(url.endsWith("/originals")
    ? { data: { items: [] } }
    : { data: { state: "draft", news_id: "n-2", awards: [{ title: "Driver of the Season", name: "Lena" }], originals: [] } }));
  apiMock.post.mockResolvedValue({ data: { news_id: "n-2", state: "updated" } });
  render(<NewsDraftButton kind="series" id="s-1" finished allowed withAwards />);
  await waitFor(() => expect(screen.getByTestId("news-draft-button").textContent).toBe("News-Entwurf öffnen"));
  fireEvent.click(screen.getByTestId("news-draft-button"));
  expect(screen.getByTestId("news-draft-award-title-0").value).toBe("Driver of the Season");
  fireEvent.click(screen.getByTestId("news-draft-award-add"));
  fireEvent.change(screen.getByTestId("news-draft-award-title-1"), { target: { value: " Rookie " } });
  fireEvent.click(screen.getByTestId("news-draft-award-add"));
  fireEvent.click(screen.getByTestId("news-draft-confirm"));
  await waitFor(() => expect(navigateMock).toHaveBeenCalledWith("/admin/news/n-2"));
  expect(apiMock.post).toHaveBeenCalledWith("/admin/news-drafts", {
    kind: "series", id: "s-1", awards: [{ title: "Driver of the Season", name: "Lena" }, { title: "Rookie", name: "" }], originals: [],
  });
});

test("Serie mit bearbeitetem Entwurf: kein Dialog, nur öffnen", async () => {
  apiMock.get.mockResolvedValue({ data: { state: "edited", news_id: "n-3", awards: [] } });
  apiMock.post.mockResolvedValue({ data: { news_id: "n-3", state: "edited" } });
  render(<NewsDraftButton kind="series" id="s-1" finished allowed withAwards />);
  await waitFor(() => expect(screen.getByTestId("news-draft-button").textContent).toBe("News-Entwurf öffnen"));
  fireEvent.click(screen.getByTestId("news-draft-button"));
  expect(screen.queryByTestId("news-draft-dialog")).toBeNull();
  await waitFor(() => expect(navigateMock).toHaveBeenCalledWith("/admin/news/n-3"));
  expect(apiMock.post).toHaveBeenCalledWith("/admin/news-drafts", { kind: "series", id: "s-1" });
});

test("Serie: Bilder des Veranstalters auswählen - die gemerkten sind vorgewählt", async () => {
  apiMock.get.mockImplementation((url) => Promise.resolve(url.endsWith("/originals")
    ? { data: { items: [{ id: "o-1", url: "/api/x/o-1", caption: "R1 – Rennen", width: 64, height: 40 }, { id: "o-2", url: "/api/x/o-2", caption: "R2 – Rennen" }] } }
    : { data: { state: "draft", news_id: "n-4", awards: [], originals: ["o-1"] } }));
  apiMock.post.mockResolvedValue({ data: { news_id: "n-4", state: "updated" } });
  render(<NewsDraftButton kind="series" id="s-1" finished allowed withAwards />);
  await waitFor(() => expect(screen.getByTestId("news-draft-button").textContent).toBe("News-Entwurf öffnen"));
  fireEvent.click(screen.getByTestId("news-draft-button"));
  await waitFor(() => expect(screen.getByTestId("news-draft-original-o-1").getAttribute("aria-pressed")).toBe("true"));
  expect(apiMock.get).toHaveBeenCalledWith("/admin/news-drafts/series/s-1/originals");
  fireEvent.click(screen.getByTestId("news-draft-original-o-1"));
  fireEvent.click(screen.getByTestId("news-draft-original-o-2"));
  fireEvent.click(screen.getByTestId("news-draft-confirm"));
  await waitFor(() => expect(navigateMock).toHaveBeenCalledWith("/admin/news/n-4"));
  expect(apiMock.post.mock.calls[0][1].originals).toEqual(["o-2"]);
});

test("Serie ohne öffentliche Bilder: ein Satz statt leerer Fläche", async () => {
  apiMock.get.mockImplementation((url) => Promise.resolve(url.endsWith("/originals") ? { data: { items: [] } } : { data: { state: "none" } }));
  render(<NewsDraftButton kind="series" id="s-1" finished allowed withAwards />);
  fireEvent.click(screen.getByTestId("news-draft-button"));
  await waitFor(() => expect(screen.getByTestId("news-draft-originals").textContent).toContain("Keine öffentlichen Bilder"));
});
