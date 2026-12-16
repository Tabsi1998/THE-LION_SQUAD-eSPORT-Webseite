import { act, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { WHATS_NEW_SEEN_KEY } from "@/lib/whatsNew";
import { runAtTestClock } from "@/testClock";

// Feste Uhr (#1307): die Datums-Texte lassen das laufende Jahr weg und sagen „heute“/„morgen“.
runAtTestClock();

// „Neu auf der Website“ (#1240): /neu zeigt die Einträge, neueste oben; der Link in der Fußzeile trägt einen Punkt,
// solange seit dem letzten Besuch etwas dazugekommen ist - das Öffnen der Seite löscht ihn.

vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/hooks/useDocumentTitle", () => ({ useDocumentTitle: () => {} }));
const apiMock = { get: vi.fn(async () => ({ data: { items: [] } })) };
vi.mock("@/lib/api", () => ({ api: apiMock }));

const { default: WhatsNewPage } = await import("./WhatsNewPage");
const { WhatsNewLink } = await import("@/components/tls/WhatsNewLink");

const DATA = { items: [
  { date: "2026-09-01", text: "Ältere Neuerung." },
  { date: "2026-10-20", text: "Neueste Neuerung.", link: "/fastlap" },
] };

beforeEach(() => {
  window.localStorage.clear();
  apiMock.get.mockClear();
});

test("/neu: neueste oben, mit Datum und Link", () => {
  render(<MemoryRouter><WhatsNewPage data={DATA} /></MemoryRouter>);
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Neu auf der Website");
  expect(screen.getByTestId("whatsnew-item-0")).toHaveTextContent("Di 20. Oktober");
  expect(screen.getByTestId("whatsnew-item-0")).toHaveTextContent("Neueste Neuerung.");
  expect(screen.getByRole("link", { name: /Ansehen/ })).toHaveAttribute("href", "/fastlap");
  expect(screen.getByTestId("whatsnew-item-1")).toHaveTextContent("Ältere Neuerung.");
});

test("Punkt am Link nur bei Neuem seit dem letzten Besuch; /neu öffnen löscht ihn", () => {
  window.localStorage.setItem(WHATS_NEW_SEEN_KEY, JSON.stringify({ date: "2026-09-01", count: 1 }));
  render(<MemoryRouter><WhatsNewLink data={DATA} /></MemoryRouter>);
  expect(screen.getByTestId("footer-whatsnew")).toHaveAttribute("href", "/neu");
  expect(screen.getByTestId("footer-whatsnew-dot")).toBeInTheDocument();

  act(() => { render(<MemoryRouter><WhatsNewPage data={DATA} /></MemoryRouter>); });
  expect(screen.queryByTestId("footer-whatsnew-dot")).toBeNull();
  expect(JSON.parse(window.localStorage.getItem(WHATS_NEW_SEEN_KEY))).toEqual({ date: "2026-10-20", count: 1 });
});

test("erster Besuch: kein Punkt", () => {
  render(<MemoryRouter><WhatsNewLink data={DATA} /></MemoryRouter>);
  expect(screen.getByTestId("footer-whatsnew")).toHaveTextContent("Neu");
  expect(screen.queryByTestId("footer-whatsnew-dot")).toBeNull();
});

test("/neu zeigt die freigegebenen Update-Notizen oben und merkt die neueste als gelesen (#3056)", async () => {
  apiMock.get.mockResolvedValueOnce({ data: { items: [
    { id: "n2", title: "Die Website lädt sich selbst neu", text: "Du musst nichts mehr anklicken.\n\nViel Spaß!", version: "1.140.0", published_at: "2026-10-20T08:00:00Z", image_url: null },
    { id: "n1", title: "Ältere Notiz", text: "Das war früher neu. Schon lange her.", version: null, published_at: "2026-09-01T08:00:00Z", image_url: null },
  ] } });
  render(<MemoryRouter><WhatsNewPage data={DATA} /></MemoryRouter>);
  const newest = await screen.findByTestId("member-update-n2");
  expect(apiMock.get).toHaveBeenCalledWith("/member-updates");
  expect(newest).toHaveTextContent("Die Website lädt sich selbst neu");
  expect(newest).toHaveTextContent("Version 1.140.0");
  expect(newest.querySelectorAll("p")).toHaveLength(3);
  expect(screen.getByTestId("member-update-n1")).toBeInTheDocument();
  expect(window.localStorage.getItem("tls-member-update-seen")).toBe("n2");
});
