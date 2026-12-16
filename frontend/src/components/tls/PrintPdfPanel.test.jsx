import { fireEvent, render, screen } from "@testing-library/react";

// Druck-PDFs (#2781): Links zu den Fassungen, Prüfung mit Warnungen und Hinweisen aus dem Server.

const apiMock = { get: vi.fn(), defaults: { baseURL: "https://lionsquad.test/api" } };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (_e, fallback) => fallback }));

const { EVENT_PRINTS, PrintPdfPanel, TOURNAMENT_PRINTS, printBase } = await import("./PrintPdfPanel");

beforeEach(() => vi.clearAllMocks());

test("Links führen zu den Druck-PDFs des Events", () => {
  render(<PrintPdfPanel kind="event" id="e/1" items={EVENT_PRINTS} />);
  expect(screen.getByTestId("print-pdfs-flyer-a6")).toHaveAttribute("href", "https://lionsquad.test/api/exports/events/e%2F1/print/flyer.pdf?format=a6");
  expect(screen.getByTestId("print-pdfs-poster-a2")).toHaveAttribute("href", "https://lionsquad.test/api/exports/events/e%2F1/print/poster.pdf?format=a2");
  expect(screen.getByTestId("print-pdfs-flyer-a5")).toHaveClass("tls-btn", "tls-btn--secondary");
});

test("Turnier: Plakat und Aufsteller", () => {
  expect(printBase("tournament", "t1")).toBe("/exports/tournaments/t1/print");
  render(<PrintPdfPanel kind="tournament" id="t1" items={TOURNAMENT_PRINTS} />);
  expect(screen.getByTestId("print-pdfs-stations")).toHaveAttribute("href", "https://lionsquad.test/api/exports/tournaments/t1/print/stations.pdf");
});

test("Prüfung zeigt Warnungen, Hinweise und Sponsoren", async () => {
  apiMock.get.mockResolvedValue({ data: {
    warnings: ["Bild: nur 94 dpi im Druck (A2), empfohlen 300 dpi – größeres Bild hochladen."],
    hints: ["Keine Stationen am Turnier – der Aufsteller kommt als leeres Schild zum Beschriften."],
    sponsors: ["Sponsor Eins", "Partner Zwei"], url: "https://lionsquad.at/events/cup", items: [],
  } });
  render(<PrintPdfPanel kind="event" id="e1" items={EVENT_PRINTS} />);
  fireEvent.click(screen.getByTestId("print-pdfs-check"));
  expect(await screen.findByTestId("print-pdfs-warnings")).toHaveTextContent("nur 94 dpi");
  expect(apiMock.get).toHaveBeenCalledWith("/exports/events/e1/print/check");
  expect(screen.getByTestId("print-pdfs-hints")).toHaveTextContent("leeres Schild");
  expect(screen.getByTestId("print-pdfs-sponsors")).toHaveTextContent("Sponsor Eins, Partner Zwei");
});

test("ohne Warnungen: druckfertig; Fehler der Prüfung wird gezeigt", async () => {
  apiMock.get.mockResolvedValueOnce({ data: { warnings: [], hints: [], sponsors: [], url: "https://x", items: [] } });
  render(<PrintPdfPanel kind="event" id="e1" items={EVENT_PRINTS} />);
  fireEvent.click(screen.getByTestId("print-pdfs-check"));
  expect(await screen.findByTestId("print-pdfs-ok")).toHaveTextContent("druckfertig");
  apiMock.get.mockRejectedValueOnce(new Error("kaputt"));
  fireEvent.click(screen.getByTestId("print-pdfs-check"));
  expect(await screen.findByTestId("print-pdfs-error")).toHaveTextContent("Die Prüfung ging nicht.");
});

test("Vorschau: Bild der gewählten Fassung, Seiten blättern, Bildschirm-PDF", async () => {
  render(<PrintPdfPanel kind="event" id="e1" items={EVENT_PRINTS} version={2} />);
  expect(screen.queryByTestId("print-pdfs-preview-image")).not.toBeInTheDocument();
  fireEvent.change(screen.getByTestId("print-pdfs-preview-select"), { target: { value: "flyer-a5" } });
  const image = screen.getByTestId("print-pdfs-preview-image");
  expect(image).toHaveAttribute("src", "https://lionsquad.test/api/exports/events/e1/print/flyer.png?format=a5&page=1&v=2");
  expect(image).toHaveAttribute("alt", "Vorschau Flyer A5, Vorderseite");
  expect(image).toHaveAttribute("width", "600");
  expect(screen.getByTestId("print-pdfs-screen")).toHaveAttribute("href", "https://lionsquad.test/api/exports/events/e1/print/flyer.pdf?format=a5&screen=true");
  expect(screen.getByTestId("print-pdfs-preview-prev")).toBeDisabled();
  fireEvent.click(screen.getByTestId("print-pdfs-preview-next"));
  expect(screen.getByTestId("print-pdfs-preview-page")).toHaveTextContent("Seite 2 von 2 · Rückseite");
  expect(screen.getByTestId("print-pdfs-preview-image")).toHaveAttribute("src", expect.stringContaining("page=2"));
  expect(screen.getByTestId("print-pdfs-preview-next")).toBeDisabled();
  // Plakat: eine Seite, kein Blättern; der Wechsel beginnt wieder bei Seite 1.
  fireEvent.change(screen.getByTestId("print-pdfs-preview-select"), { target: { value: "poster-a3" } });
  expect(screen.getByTestId("print-pdfs-preview-image")).toHaveAttribute("src", expect.stringContaining("poster.png?format=a3&page=1"));
  expect(screen.queryByTestId("print-pdfs-preview-next")).not.toBeInTheDocument();
});

test("Aufsteller: eine Vorschau-Seite je Station", () => {
  render(<PrintPdfPanel kind="tournament" id="t1" items={TOURNAMENT_PRINTS} stationCount={3} />);
  fireEvent.change(screen.getByTestId("print-pdfs-preview-select"), { target: { value: "stations" } });
  expect(screen.getByTestId("print-pdfs-preview-page")).toHaveTextContent("Seite 1 von 3 · Aufsteller 1");
  expect(screen.getByTestId("print-pdfs-screen")).toHaveAttribute("href", "https://lionsquad.test/api/exports/tournaments/t1/print/stations.pdf?screen=true");
});

test("Prüfung meldet, ob der QR-Code gelesen wurde", async () => {
  apiMock.get.mockResolvedValueOnce({ data: { warnings: [], hints: [], sponsors: [], url: "https://x", items: [], qr_ok: true } });
  render(<PrintPdfPanel kind="event" id="e1" items={EVENT_PRINTS} />);
  fireEvent.click(screen.getByTestId("print-pdfs-check"));
  expect(await screen.findByTestId("print-pdfs-qr")).toHaveTextContent("QR-Code gelesen, führt zu https://x");
});
