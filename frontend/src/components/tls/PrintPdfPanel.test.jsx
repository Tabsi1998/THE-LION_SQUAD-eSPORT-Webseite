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
