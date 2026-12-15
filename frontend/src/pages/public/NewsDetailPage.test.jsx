import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { runAtTestClock } from "@/testClock";

// Feste Uhr (#1307): die Datums-Texte lassen das laufende Jahr weg und sagen „heute“/„morgen“.
runAtTestClock();

// News-Detail am PC breit: Artikel links, Seitenleiste rechts mit Angaben, Teilen, Verknüpftem und
// weiteren News (ohne den eigenen Beitrag); eine Überschrift, die den Titel wiederholt, fällt weg.

const apiMock = { get: vi.fn() };
const toastMock = { success: vi.fn(), error: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, resolveMediaUrl: (v) => v || "" }));
vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/hooks/useApiInvalidation", () => ({ useApiInvalidation: () => {} }));
vi.mock("@/hooks/useDocumentTitle", () => ({ useDocumentTitle: () => {} }));
vi.mock("@/hooks/useCanonicalSlugRedirect", () => { const accepts = () => true; return { useCanonicalSlugRedirect: () => {}, useRequestSlug: (slug) => slug, useSlugAlias: (slug) => ({ requestSlug: slug, aliasId: null, accepts }) }; });
vi.mock("sonner", () => ({ toast: toastMock }));

const { default: NewsDetailPage, stripLeadingTitle, readingMinutes, splitAfterFirstParagraph, previewText } = await import("./NewsDetailPage");

const POST = {
  id: "n1", slug: "mario-kart-abgesagt", title: "Mario Kart 8 Deluxe Championship 2026 abgesagt", category: "events", pinned: true,
  published_at: "2026-08-25T10:00:00Z", author_name: "Tabsi98", excerpt: "Die Championship muss leider abgesagt werden.",
  banner_url: "/api/static/uploads/mk8.webp",
  content: "# Mario Kart 8 Deluxe Championship 2026 abgesagt\n\nLeider müssen wir euch heute mitteilen, dass das Turnier nicht stattfinden kann.\n\n## Zu wenige Anmeldungen\n\nText.",
  content_embeds: [], mentioned_users: [],
  linked_events: [{ id: "e1", name: "Frühjahrsmesse 2027", slug: "fruehjahrsmesse-2027", start_date: "2027-03-20" }],
};
const LIST = [
  { id: "n1", slug: "mario-kart-abgesagt", title: POST.title, published_at: POST.published_at },
  { id: "n2", slug: "smash-anmeldung", title: "Anmeldung für das Smash-Turnier ist geöffnet", published_at: "2026-08-20T10:00:00Z", banner_url: "/api/static/uploads/smash.png" },
  { id: "n3", slug: "platz-3", title: "Platz 3 in der Racing League", published_at: "2026-08-10T10:00:00Z" },
];

function renderPage() {
  return render(
    <MemoryRouter initialEntries={["/news/mario-kart-abgesagt"]}>
      <Routes><Route path="/news/:slug" element={<NewsDetailPage />} /></Routes>
    </MemoryRouter>
  );
}

beforeEach(() => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/news/mario-kart-abgesagt") return { data: POST };
    if (url.startsWith("/news?")) return { data: LIST };
    throw new Error(`unbekannt: ${url}`);
  });
  toastMock.success.mockReset();
});

test("Artikel und Seitenleiste: Titel einmal, Angaben, Verknüpftes, weitere News ohne den eigenen Beitrag", async () => {
  renderPage();
  expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Mario Kart 8 Deluxe Championship 2026 abgesagt");
  const article = screen.getByTestId("news-article");
  // Die erste Überschrift im Text wiederholt den Titel - sie steht nicht ein zweites Mal.
  expect(article.querySelectorAll("h1")).toHaveLength(1);
  expect(article).toHaveTextContent("Zu wenige Anmeldungen");
  expect(screen.getByTestId("news-meta")).toHaveTextContent("Von Tabsi98");
  expect(screen.getByTestId("news-meta")).toHaveTextContent("1 Min. Lesezeit");
  expect(screen.getByTestId("news-linked")).toHaveTextContent("Frühjahrsmesse 2027");
  const more = screen.getByTestId("news-more");
  expect(more).toHaveTextContent("Anmeldung für das Smash-Turnier");
  expect(more).toHaveTextContent("Platz 3 in der Racing League");
  expect(screen.queryByTestId("news-more-mario-kart-abgesagt")).toBeNull();
  expect(screen.getByTestId("news-share-whatsapp").getAttribute("href")).toContain(encodeURIComponent("/news/mario-kart-abgesagt"));

  const writeText = vi.fn().mockResolvedValue(undefined);
  Object.assign(navigator, { clipboard: { writeText } });
  fireEvent.click(screen.getByTestId("news-share-copy"));
  await waitFor(() => expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/news/mario-kart-abgesagt`));
  expect(toastMock.success).toHaveBeenCalledWith("Link kopiert.");
});

test("stripLeadingTitle nimmt nur eine Überschrift weg, die den Titel wiederholt", () => {
  expect(stripLeadingTitle("# Mario Kart abgesagt\n\nText", "Mario Kart abgesagt")).toBe("Text");
  expect(stripLeadingTitle("<h1>Mario Kart <em>abgesagt</em></h1><p>Text</p>", "Mario Kart abgesagt")).toBe("<p>Text</p>");
  expect(stripLeadingTitle("# Etwas anderes\n\nText", "Mario Kart abgesagt")).toBe("# Etwas anderes\n\nText");
  expect(stripLeadingTitle("Text ohne Überschrift", "Mario Kart abgesagt")).toBe("Text ohne Überschrift");
  // Für den Vergleich fallen alle Tags der Überschrift weg, auch verschachtelte; kaputtes Markup bleibt stehen (#1408).
  expect(stripLeadingTitle("<h2><span><b>Mario <i>Kart</i></b> abgesagt</span></h2><p>Text</p>", "Mario Kart abgesagt")).toBe("<p>Text</p>");
  expect(stripLeadingTitle("<h2><<b>b>Mario Kart abgesagt</h2><p>Text</p>", "Mario Kart abgesagt")).toBe("<h2><<b>b>Mario Kart abgesagt</h2><p>Text</p>");
  expect(readingMinutes("wort ".repeat(450))).toBe(2);
});

// News führen direkt zur Anmeldung (#1266): die Karte steht nach dem ersten Absatz, ohne Stand ändert sich nichts.
test("verknüpftes Turnier: die Anmelde-Karte steht nach dem ersten Absatz", async () => {
  const post = { ...POST, linked_events: [], linked_tournaments: [{ id: "t1", slug: "kart-cup", title: "Kart-Cup", signup: { state: "open", start_date: "2026-11-14T17:00:00Z", taken: 3, max: 8, spots_left: 5 } }] };
  apiMock.get.mockImplementation(async (url) => (url.startsWith("/news?") ? { data: LIST } : { data: post }));
  renderPage();
  const card = await screen.findByTestId("news-signup-kart-cup");
  const article = screen.getByTestId("news-article");
  const first = screen.getByText(/Leider müssen wir euch heute mitteilen/);
  const second = screen.getByText("Zu wenige Anmeldungen");
  expect(article.contains(card)).toBe(true);
  expect(first.compareDocumentPosition(card) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(card.compareDocumentPosition(second) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  // Die Seitenleiste „Verknüpft“ bleibt.
  expect(screen.getByTestId("news-linked")).toHaveTextContent("Kart-Cup");
});

test("ohne Anmelde-Stand keine Karte im Text", async () => {
  renderPage();
  await screen.findByTestId("news-article");
  expect(screen.queryByTestId("news-signups")).toBeNull();
});

test("erster Absatz: Markdown an der Leerzeile, HTML nach dem ersten </p>, nicht im Code-Block", () => {
  expect(splitAfterFirstParagraph("Eins.\n\nZwei.\n\nDrei.")).toEqual(["Eins.", "Zwei.\n\nDrei."]);
  expect(splitAfterFirstParagraph("<p>Eins</p><p>Zwei</p>")).toEqual(["<p>Eins</p>", "<p>Zwei</p>"]);
  const fence = "```";
  expect(splitAfterFirstParagraph(`${fence}\na\n\nb\n${fence}\n\nDanach`)).toEqual([`${fence}\na\n\nb\n${fence}`, "Danach"]);
  expect(splitAfterFirstParagraph("Nur einer.")).toEqual(["Nur einer.", ""]);
});

// Vorschau (#2122 NW2): was Besucher nicht sehen, trägt für das Admin-Team ein Band „Noch nicht öffentlich“.
test("Vorschau eines Entwurfs: Band mit Weg in den Editor, ohne Band für öffentliche Beiträge", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/news/mario-kart-abgesagt") return { data: { ...POST, published: false, preview: { state: "draft" } } };
    if (url.startsWith("/news?")) return { data: LIST };
    throw new Error(`unbekannt: ${url}`);
  });
  renderPage();
  const band = await screen.findByTestId("news-preview-band");
  expect(band).toHaveTextContent("Noch nicht öffentlich");
  expect(band).toHaveTextContent("Entwurf – nur das Admin-Team sieht diese Vorschau.");
  expect(screen.getByRole("link", { name: "Im Editor öffnen" })).toHaveAttribute("href", "/admin/news/n1");
});

test("ohne Vorschau-Kennzeichen kein Band", async () => {
  renderPage();
  expect(await screen.findByRole("heading", { level: 1 })).toBeInTheDocument();
  expect(screen.queryByTestId("news-preview-band")).toBeNull();
});

test("previewText: geplant mit Termin, zurückgezogen mit Datum", () => {
  expect(previewText({ state: "scheduled", published_at: "2026-11-10T17:00:00Z" })).toMatch(/^Geplant – erscheint am Di 10\. November · 18:00 von selbst\./);
  expect(previewText({ state: "withdrawn", since: "2026-10-28T09:00:00Z" })).toBe("Zurückgezogen am Mi 28. Oktober. Besucher sehen statt des Beitrags nur einen Hinweis.");
});

test("zurückgezogener Beitrag: freundlicher Hinweis statt „nicht gefunden“", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/news/mario-kart-abgesagt") throw Object.assign(new Error("weg"), { response: { status: 410, data: { detail: "Dieser Beitrag wurde zurückgezogen. Alle aktuellen News findest du auf der News-Seite." } } });
    if (url.startsWith("/news?")) return { data: LIST };
    throw new Error(`unbekannt: ${url}`);
  });
  renderPage();
  expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Beitrag zurückgezogen");
  expect(screen.getByTestId("news-error")).toHaveTextContent("Alle aktuellen News findest du auf der News-Seite.");
  expect(screen.getByRole("link", { name: /Zu den aktuellen News/ })).toHaveAttribute("href", "/news");
});

// Kanal (#1532): eine News „nur App“ zeigt die Website nicht - wer den Link bekommt (etwa aus der App geteilt), liest
// einen Hinweis auf die LionsAPP mit Knopf zum Store statt „Nicht gefunden“.
test("„nur App“: Hinweis auf die LionsAPP mit Store-Knopf statt „nicht gefunden“", async () => {
  const { setCachedBranding } = await import("@/lib/brandingEvents");
  setCachedBranding({ play_store_url: "https://play.google.com/store/apps/details?id=at.lionsquad.app" });
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/news/mario-kart-abgesagt") throw Object.assign(new Error("app"), { response: { status: 404, data: { detail: { code: "app_only", message: "Diese Nachricht gibt es nur in der LionsAPP. Öffne sie in der App." } } } });
    if (url.startsWith("/news?")) return { data: LIST };
    throw new Error(`unbekannt: ${url}`);
  });
  renderPage();
  expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Nur in der LionsAPP");
  expect(screen.getByTestId("news-error")).toHaveTextContent("Diese Nachricht gibt es nur in der LionsAPP.");
  expect(screen.getByTestId("news-app-only-play")).toHaveAttribute("href", "https://play.google.com/store/apps/details?id=at.lionsquad.app");
  expect(screen.getByRole("link", { name: /Zu den aktuellen News/ })).toHaveAttribute("href", "/news");
  setCachedBranding({});
});

test("„nur App“ ohne Store-Link: der Hinweis bleibt, fürs iPhone die TestFlight-Beta (#3080)", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/news/mario-kart-abgesagt") throw Object.assign(new Error("app"), { response: { status: 404, data: { detail: { code: "app_only", message: "Diese Nachricht gibt es nur in der LionsAPP. Öffne sie in der App." } } } });
    if (url.startsWith("/news?")) return { data: LIST };
    throw new Error(`unbekannt: ${url}`);
  });
  renderPage();
  expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Nur in der LionsAPP");
  expect(screen.queryByTestId("news-app-only-play")).toBeNull();
  expect(screen.getByTestId("news-app-only-appstore")).toHaveAttribute("href", expect.stringMatching(/^https:\/\/testflight\.apple\.com\/join\//));
  expect(screen.getByTestId("news-app-only-appstore")).toHaveTextContent("TestFlight");
});

test("previewText: nur App (#1532)", () => {
  expect(previewText({ state: "app_only" })).toBe("Erscheint nur in der LionsAPP – Besucher der Website sehen statt des Beitrags einen Hinweis auf die App.");
});

// Überholte Antwort (#2709): kommt die Antwort der vorigen News erst nach dem Wechsel, bleibt sie liegen.
test("Wechsel während die vorige News noch lädt: deren späte Antwort überschreibt die neue nicht", async () => {
  const { useNavigate } = await import("react-router-dom");
  let releaseFirst;
  const SMASH = { ...POST, id: "n2", slug: "smash-anmeldung", title: "Anmeldung für das Smash-Turnier ist geöffnet", content: "Text Smash." };
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/news/mario-kart-abgesagt") return new Promise((resolve) => { releaseFirst = () => resolve({ data: POST }); });
    if (url === "/news/smash-anmeldung") return { data: SMASH };
    if (url.startsWith("/news?")) return { data: LIST };
    throw new Error(`unbekannt: ${url}`);
  });
  function Jump() {
    const navigate = useNavigate();
    return <button type="button" onClick={() => navigate("/news/smash-anmeldung")}>zur Smash-News</button>;
  }
  render(
    <MemoryRouter initialEntries={["/news/mario-kart-abgesagt"]}>
      <Jump />
      <Routes><Route path="/news/:slug" element={<NewsDetailPage />} /></Routes>
    </MemoryRouter>
  );
  fireEvent.click(screen.getByRole("button", { name: "zur Smash-News" }));
  expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Smash-Turnier");
  releaseFirst();
  await new Promise((resolve) => setTimeout(resolve, 20));
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Smash-Turnier");
});
