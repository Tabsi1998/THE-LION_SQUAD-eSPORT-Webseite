import { render, screen } from "@testing-library/react";

// Hauptsponsor-Banner (#880): auf der Startseite (Spotlight) groß über dem Laufband - nur beim Hauptsponsor mit
// Banner aus dem Vereinsmodul; das Laufband im Footer bleibt ohne.

const apiMock = { get: vi.fn() };
vi.mock("@/lib/api", () => ({ API: "/api", api: apiMock, resolveMediaUrl: (value) => value || "" }));
vi.mock("@/hooks/useApiInvalidation", () => ({ useApiInvalidation: () => {} }));
vi.mock("@/components/tls/SmartLogo", () => ({ SmartLogo: ({ alt }) => <img alt={alt} /> }));

const { SponsorTicker } = await import("./SponsorTicker");

const MAIN = { id: "m", name: "Alpha Energy", tier: "main", link: "https://alpha.test", logo_url: "/api/static/uploads/a-logo.png",
  banner_url: "/api/static/uploads/dolibarr-partner-7-banner-dark-abc.jpg" };
const GOLD = { id: "g", name: "Beta", tier: "gold", logo_url: "/uploads/b.png", banner_url: "/api/static/uploads/b-banner.jpg" };

beforeEach(() => apiMock.get.mockReset());

test("Spotlight: der Banner des Hauptsponsors steht über dem Laufband, mit Link", async () => {
  apiMock.get.mockResolvedValue({ data: [GOLD, MAIN] });
  render(<SponsorTicker placement="home" spotlight />);
  const block = await screen.findByTestId("sponsor-main-banner");
  expect(block).toHaveTextContent("Hauptsponsor");
  // Klicks zählen (#1955): der Link geht über die zählende Weiterleitung, die Stelle heißt „banner“.
  expect(block.querySelector("a")).toHaveAttribute("href", "/api/sponsors/m/besuch?quelle=banner");
  expect(block.querySelector("img")).toHaveAttribute("src", MAIN.banner_url);
  expect(apiMock.get).toHaveBeenCalledWith("/sponsors?placement=home");
  // Darunter das Band mit der Überschrift „Sponsoren“ (#968) - beide Logos, nahtlos ab zwei.
  expect(screen.getByTestId("sponsor-ticker-title")).toHaveTextContent("Sponsoren");
  expect(screen.getByTestId("sponsor-ticker-band")).toHaveAttribute("data-marquee", "1");
  expect(screen.getAllByTitle("Beta")[0]).not.toHaveAttribute("href");
});

test("ohne Hauptsponsor-Banner und im Footer-Laufband kein Banner", async () => {
  apiMock.get.mockResolvedValue({ data: [GOLD] });
  const { unmount } = render(<SponsorTicker placement="home" spotlight />);
  await screen.findByTestId("sponsor-ticker");
  expect(screen.queryByTestId("sponsor-main-banner")).toBeNull();
  unmount();

  apiMock.get.mockResolvedValue({ data: [MAIN, GOLD] });
  render(<SponsorTicker placement="footer" compact />);
  await screen.findByTestId("sponsor-ticker");
  expect(screen.queryByTestId("sponsor-main-banner")).toBeNull();
  expect(screen.queryByTestId("sponsor-ticker-title")).toBeNull();
  // Ohne `heading` (Handy-Menü) bleibt das kompakte Band ohne Überschrift.
  expect(screen.queryByTestId("sponsor-ticker-heading")).toBeNull();
});

test("im Footer trägt das kompakte Band die kleine Überschrift", async () => {
  apiMock.get.mockResolvedValue({ data: [MAIN, GOLD] });
  render(<SponsorTicker placement="footer" compact heading="Sponsoren" />);
  expect(await screen.findByTestId("sponsor-ticker-heading")).toHaveTextContent("Sponsoren");
  expect(screen.getByTestId("sponsor-ticker")).toHaveAttribute("aria-label", "Sponsoren");
});

// Pakete (#2928): Gold „hervorgehoben“, Platin „prominenteste Platzierung“ - auch in Fußzeile und Startseiten-Band
// stehen höhere Stufen größer, wie schon auf /sponsors.
const PLATIN = { id: "p", name: "Platinfirma", tier: "platinum", logo_url: "/uploads/p.png" };
const SILBER = { id: "s", name: "Silberfirma", tier: "silver", logo_url: "/uploads/s.png" };
const BRONZE = { id: "b", name: "Bronzefirma", tier: "bronze", logo_url: "/uploads/r.png" };

function heightRem(className) {
  // Die Basis-Höhe (Handy) als rem: „h-12“ = 3rem, „h-[4.75rem]“ = 4.75rem.
  const token = className.split(/\s+/).find((part) => /^h-/.test(part));
  const arbitrary = token.match(/^h-\[(\d+(?:\.\d+)?)rem\]$/);
  return arbitrary ? Number(arbitrary[1]) : Number(token.slice(2)) / 4;
}

test.each([
  ["Fußzeile", { placement: "footer", compact: true }],
  ["Startseite", { placement: "home", spotlight: true }],
])("%s: Logos nach Stufe groß - Hauptsponsor und Platin vor Gold vor Silber vor Bronze", async (_label, props) => {
  apiMock.get.mockResolvedValue({ data: [{ ...MAIN, banner_url: "" }, PLATIN, GOLD, SILBER, BRONZE] });
  render(<SponsorTicker {...props} />);
  await screen.findByTestId("sponsor-ticker-band");
  const size = (name) => heightRem(screen.getAllByTitle(name)[0].className);
  expect(size("Alpha Energy")).toBe(size("Platinfirma"));
  expect(size("Platinfirma")).toBeGreaterThan(size("Beta"));
  expect(size("Beta")).toBeGreaterThan(size("Silberfirma"));
  expect(size("Silberfirma")).toBeGreaterThan(size("Bronzefirma"));
});

test("Fußzeile: auch Bronze bleibt mindestens so groß wie die Partner darunter", async () => {
  const { sponsorBoxClass } = await import("./SponsorTicker");
  expect(heightRem(sponsorBoxClass("bronze", { compact: true }))).toBeGreaterThanOrEqual(heightRem("h-8 w-24 sm:w-28 md:h-9 md:w-32"));
  // Unbekannte oder alte Stufen wie Bronze.
  expect(sponsorBoxClass("supporter", { compact: true })).toBe(sponsorBoxClass("bronze", { compact: true }));
});

// TAB-745: das TV-Band füllte 5 Sponsoren auf 16 Logos auf - am Bildschirm stand dasselbe Logo mehrfach. Jetzt eine
// Runde plus Kopie, und passt die Runde ins Band, stehen alle still und jedes Logo genau einmal da.
const FIVE = [MAIN, GOLD, PLATIN, SILBER, BRONZE];

test("TV-Band: mehr Sponsoren als Platz laufen ohne Auffüllen - jedes Logo einmal plus die Kopie", async () => {
  apiMock.get.mockResolvedValue({ data: FIVE });
  const { SponsorGrid } = await import("./SponsorTicker");
  render(<SponsorGrid max={4} marquee />);
  const grid = await screen.findByTestId("sponsor-grid");
  expect(grid).toHaveAttribute("data-mode", "marquee");
  expect(screen.getAllByTitle("Bronzefirma")).toHaveLength(2);
});

test("TV-Band: passt die Runde in die Leiste, steht sie still - jedes Logo genau einmal", async () => {
  apiMock.get.mockResolvedValue({ data: FIVE });
  const spies = [
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockImplementation(function clientWidth() {
      return this.dataset?.testid === "sponsor-grid" ? 3000 : 0;
    }),
    vi.spyOn(HTMLElement.prototype, "offsetWidth", "get").mockImplementation(function offsetWidth() {
      return this.title ? 300 : 0;
    }),
  ];
  try {
    const { SponsorGrid } = await import("./SponsorTicker");
    render(<SponsorGrid max={4} marquee />);
    await screen.findAllByTitle("Bronzefirma");
    expect(screen.getByTestId("sponsor-grid")).toHaveAttribute("data-mode", "static");
    for (const sponsor of FIVE) expect(screen.getAllByTitle(sponsor.name)).toHaveLength(1);
  } finally {
    spies.forEach((spy) => spy.mockRestore());
  }
});
