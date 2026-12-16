import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Sponsorenseite (#405): „Seit … dabei“ bei den großen Stufen, ehemalige Unterstützer mit ihren
// Jahren unten - und ohne Ehemalige gibt es den Abschnitt nicht.

const apiMock = { get: vi.fn() };
const keepaliveRequest = vi.fn(async () => null);
vi.mock("@/lib/api", () => ({ API: "https://api.test/api", api: apiMock, keepaliveRequest, resolveMediaUrl: (value) => value || "" }));
vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/components/tls/SmartLogo", () => ({ SmartLogo: ({ alt }) => <img alt={alt} /> }));
vi.mock("@/hooks/useApiInvalidation", () => ({ useApiInvalidation: () => {} }));
vi.mock("@/hooks/useDocumentTitle", () => ({ useDocumentTitle: () => {} }));

const SponsorsPage = (await import("./SponsorsPage")).default;

const ACTIVE = [
  { id: "a", name: "Alpha Energy", tier: "gold", logo_url: "/uploads/a.png", since_year: 2024 },
  { id: "b", name: "Beta", tier: "bronze", logo_url: "/uploads/b.png", since_year: 2025 },
];

function mockApi(former) {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/sponsors") return { data: ACTIVE };
    if (url === "/sponsors/former") return { data: former };
    return { data: [] };
  });
}

test("Seit-Jahr nur bei großen Stufen, Ehemalige mit Jahren", async () => {
  mockApi([{ id: "d", name: "Delta Bank", tier: "silver", logo_url: "/uploads/d.png", since_year: 2022, until_year: 2025 }, { id: "e", name: "Epsilon", logo_url: "/uploads/e.png", until_year: 2023 }]);
  render(<MemoryRouter><SponsorsPage /></MemoryRouter>);
  expect(await screen.findByTestId("sponsor-since-a")).toHaveTextContent("Seit 2024 dabei");
  expect(screen.queryByTestId("sponsor-since-b")).toBeNull();
  const former = await screen.findByTestId("sponsors-former");
  expect(former).toHaveTextContent("Ehemalige Unterstützer");
  expect(screen.getByTestId("sponsor-former-d")).toHaveTextContent("2022–2025");
  expect(screen.getByTestId("sponsor-former-e")).toHaveTextContent("2023");
});

test("ohne Ehemalige kein Abschnitt", async () => {
  mockApi([]);
  render(<MemoryRouter><SponsorsPage /></MemoryRouter>);
  await screen.findByTestId("sponsor-a");
  expect(screen.queryByTestId("sponsors-former")).toBeNull();
});

test("Banner aus dem Vereinsmodul statt des Logos in der Karte - nur wo es einen gibt (#880, TAB-745)", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/sponsors") return { data: [{ ...ACTIVE[0], banner_url: "/api/static/uploads/dolibarr-partner-7-banner-dark-abc.jpg" }, ACTIVE[1]] };
    return { data: [] };
  });
  render(<MemoryRouter><SponsorsPage /></MemoryRouter>);
  const banner = await screen.findByTestId("sponsor-banner-a");
  expect(banner.querySelector("img")).toHaveAttribute("src", "/api/static/uploads/dolibarr-partner-7-banner-dark-abc.jpg");
  expect(banner.querySelector("img")).toHaveAttribute("alt", "Alpha Energy");
  expect(screen.getByTestId("sponsor-a")).toContainElement(banner);
  expect(screen.queryByTestId("sponsor-banner-b")).toBeNull();
});

test("je Karte genau ein Bild in jeder Stufe: ohne Banner, Banner und Logo als verschiedene Dateien, Banner gleich Logo (TAB-548, TAB-745)", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/sponsors") return { data: [
      { ...ACTIVE[0], banner_url: "/uploads/a-banner.jpg" },
      ACTIVE[1],
      { id: "c", name: "Gamma", tier: "gold", logo_url: "/uploads/c.png", banner_url: "/uploads/c.png" },
      // Wie die Bronze-Karte vom 15.12.: Banner und Logo sind zwei Dateien mit derselben Marke.
      { id: "r", name: "Raiffeisen", tier: "bronze", logo_url: "/api/static/uploads/dolibarr-partner-9-logo-dark-111.png",
        banner_url: "/api/static/uploads/dolibarr-partner-9-banner-dark-222.png" },
      ...["main", "platinum", "silver"].map((tier) => ({ id: `t-${tier}`, name: `Stufe ${tier}`, tier, logo_url: `/uploads/${tier}.png`, banner_url: `/uploads/${tier}-banner.png` })),
    ] };
    return { data: [] };
  });
  render(<MemoryRouter><SponsorsPage /></MemoryRouter>);
  const own = await screen.findByTestId("sponsor-a");
  expect(own.querySelectorAll("img")).toHaveLength(1);
  expect(own.querySelector("img")).toHaveAttribute("src", "/uploads/a-banner.jpg");
  const bronze = screen.getByTestId("sponsor-r");
  expect(bronze.querySelectorAll("img")).toHaveLength(1);
  expect(bronze.querySelector("img")).toHaveAttribute("src", "/api/static/uploads/dolibarr-partner-9-banner-dark-222.png");
  for (const tier of ["main", "platinum", "silver"]) {
    expect(screen.getByTestId(`sponsor-t-${tier}`).querySelectorAll("img")).toHaveLength(1);
  }
  const plain = screen.getByTestId("sponsor-b").querySelectorAll("img");
  expect(plain).toHaveLength(1);
  expect(plain[0]).toHaveAttribute("alt", "Beta");
  const same = screen.getByTestId("sponsor-c");
  expect(same.querySelectorAll("img")).toHaveLength(1);
  expect(screen.queryByTestId("sponsor-banner-c")).toBeNull();
});

test("Klicks zählen (#1955): Logos mit Link gehen über die Zähl-Weiterleitung, je Stelle eigene Quelle - ohne Link kein Ziel", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/sponsors") return { data: [{ ...ACTIVE[0], link: "https://alpha.example" }, ACTIVE[1]] };
    if (url === "/sponsors/former") return { data: [{ id: "d", name: "Delta Bank", logo_url: "/uploads/d.png", link: "https://delta.example", until_year: 2025 }] };
    return { data: [] };
  });
  render(<MemoryRouter><SponsorsPage /></MemoryRouter>);
  const alpha = await screen.findByTestId("sponsor-a");
  expect(alpha).toHaveAttribute("href", "https://api.test/api/sponsors/a/besuch?quelle=sponsors-page");
  expect(alpha).toHaveAttribute("target", "_blank");
  expect(screen.getByTestId("sponsor-b")).not.toHaveAttribute("href");
  expect(await screen.findByTestId("sponsor-former-d")).toHaveAttribute("href", "https://api.test/api/sponsors/d/besuch?quelle=former");
});

test("Sichtbarkeit (#1955): ein Logo zählt erst halb im Bild, je Stelle eigene Quelle, gemeldet nur die Kennungen", async () => {
  const observers = [];
  class FakeObserver {
    constructor(callback) { this.callback = callback; this.nodes = new Set(); observers.push(this); }
    observe(node) { this.nodes.add(node); }
    unobserve(node) { this.nodes.delete(node); }
    disconnect() { this.nodes.clear(); }
  }
  vi.stubGlobal("IntersectionObserver", FakeObserver);
  keepaliveRequest.mockClear();
  try {
    mockApi([{ id: "d", name: "Delta Bank", logo_url: "/uploads/d.png", until_year: 2025 }]);
    const view = render(<MemoryRouter><SponsorsPage /></MemoryRouter>);
    const alpha = await screen.findByTestId("sponsor-a");
    const delta = await screen.findByTestId("sponsor-former-d");
    // Aktive und ehemalige Sponsoren haben je einen eigenen Beobachter - die Quelle steht so richtig im Bericht.
    const watching = (node) => observers.find((observer) => observer.nodes.has(node));
    expect(watching(alpha)).toBeTruthy();
    expect(watching(delta)).toBeTruthy();
    expect(watching(alpha)).not.toBe(watching(delta));
    const show = (node, ratio) => act(async () => {
      watching(node).callback([{ target: node, isIntersecting: ratio > 0, intersectionRatio: ratio }]);
    });
    await show(screen.getByTestId("sponsor-b"), 0.3); // nur angeschnitten: zählt nicht
    await show(alpha, 0.8);
    await show(delta, 1);
    await waitFor(() => expect(keepaliveRequest).toHaveBeenCalledTimes(2), { timeout: 4000 });
    const calls = keepaliveRequest.mock.calls.map(([method, path, body]) => [method, path, body]);
    expect(calls).toEqual(expect.arrayContaining([
      ["POST", "/sponsors/sichtbar", { quelle: "sponsors-page", sponsor_ids: ["a"] }],
      ["POST", "/sponsors/sichtbar", { quelle: "former", sponsor_ids: ["d"] }],
    ]));
    view.unmount();
  } finally {
    vi.unstubAllGlobals();
  }
});

// Sponsor werden (#1254): mit gepflegten Inhalten Zahlen, Leistungen je Stufe und „Unterlagen anfordern“; ohne bleibt
// die kleine Karte, die aufs Kontaktformular führt.
const OFFER = {
  available: true, intro: "Mit eurer Hilfe bleiben Startgelder niedrig.", tiers: ["gold", "silver", "bronze"], pdf_url: "/api/sponsoring/offer/pdf",
  numbers: [{ value: "2.400", label: "Besuche im Monat" }, { value: "214", label: "im Discord", counted: true }],
  benefits: [{ label: "Logo auf TV und Beamer", tiers: ["gold"] }, { label: "Logo im Laufband", tiers: ["gold", "silver", "bronze"] }],
};

test("mit Inhalten: Zahlen, Leistungen je Stufe (Karten und Tabelle), Unterlagen und Mappe", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/sponsors") return { data: ACTIVE };
    if (url === "/sponsoring/offer") return { data: OFFER };
    return { data: [] };
  });
  render(<MemoryRouter><SponsorsPage /></MemoryRouter>);
  const section = await screen.findByTestId("sponsors-offer");
  expect(section).toHaveAttribute("id", "sponsor-werden");
  expect(screen.getByTestId("sponsors-offer-numbers")).toHaveTextContent("2.400Besuche im Monat");
  expect(screen.getByTestId("sponsors-offer-tier-gold")).toHaveTextContent("Logo auf TV und Beamer");
  expect(screen.getByTestId("sponsors-offer-tier-bronze")).not.toHaveTextContent("Logo auf TV und Beamer");
  const rows = screen.getByTestId("sponsors-offer-table").querySelectorAll("tbody tr");
  expect(rows).toHaveLength(2);
  expect(rows[0].querySelectorAll('[aria-label="ja"]')).toHaveLength(1);
  expect(rows[1].querySelectorAll('[aria-label="ja"]')).toHaveLength(3);
  expect(screen.getByTestId("sponsors-offer-contact")).toHaveAttribute("href", `/contact?topic=sponsorship&subject=${encodeURIComponent("Sponsoring: Unterlagen anfordern")}`);
  expect(screen.getByTestId("sponsors-offer-pdf")).toHaveAttribute("href", "https://api.test/api/sponsoring/offer/pdf");
  expect(screen.getByTestId("sponsors-become-card")).toHaveAttribute("href", "/sponsors#sponsor-werden");
});

// Viele Leistungen mit Bereich (#2723, Paketbeschreibung): Tabelle und Karten gliedern nach Bereich; dieselbe Bezeichnung in zwei
// Bereichen sind zwei Zeilen (Schlüssel aus Bereich und Bezeichnung - vorher fiel eine weg).
test("viele Leistungen: nach Bereich gegliedert, gleiche Bezeichnung in zwei Bereichen bleibt zweimal", async () => {
  const many = [
    ...["Logo inkl. Verlinkung", "Zusätzliche Platzierung", "Hervorgehobene Platzierung"].map((label) => ({ label, group: "Website", tiers: ["gold", "silver"] })),
    ...["1 Nennung", "2–3 Nennungen", "Regelmäßige Nennungen"].map((label) => ({ label, group: "Social Media", tiers: ["gold"] })),
    { label: "Logo-Druck", group: "Print & Merchandise", tiers: ["gold"] },
    { label: "Logo-Druck", group: "Grafiken & Medien", tiers: ["gold", "bronze"] },
    { label: "Prominente Platzierung", group: "Grafiken & Medien", tiers: ["gold"] },
  ];
  const errors = vi.spyOn(console, "error").mockImplementation(() => {});
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/sponsors") return { data: ACTIVE };
    if (url === "/sponsoring/offer") return { data: { ...OFFER, benefits: many } };
    return { data: [] };
  });
  render(<MemoryRouter><SponsorsPage /></MemoryRouter>);
  const table = await screen.findByTestId("sponsors-offer-table");
  const groups = [...table.querySelectorAll("tbody th[scope='colgroup']")].map((cell) => cell.textContent);
  expect(groups).toEqual(["Website", "Social Media", "Print & Merchandise", "Grafiken & Medien"]);
  expect([...table.querySelectorAll("tbody td:first-child")].filter((cell) => cell.textContent === "Logo-Druck")).toHaveLength(2);
  expect(screen.getByTestId("sponsors-offer-tier-bronze")).toHaveTextContent("Grafiken & Medien");
  expect(screen.getByTestId("sponsors-offer-tier-bronze")).not.toHaveTextContent("Website");
  expect(errors.mock.calls.some((call) => String(call[0]).includes("same key"))).toBe(false);
  errors.mockRestore();
});

test("ohne Inhalte bleibt die kleine Karte zum Kontaktformular", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/sponsors") return { data: ACTIVE };
    if (url === "/sponsoring/offer") return { data: { available: false } };
    return { data: [] };
  });
  render(<MemoryRouter><SponsorsPage /></MemoryRouter>);
  await screen.findByTestId("sponsor-a");
  expect(screen.queryByTestId("sponsors-offer")).toBeNull();
  expect(screen.getByTestId("sponsors-become-card")).toHaveAttribute("href", "/contact");
});

// #2412: kommt die Liste nicht, steht ein Ladefehler mit „Nochmal versuchen“ da - nicht „noch nichts da“.
test("Sponsoren: Ladefehler mit „Nochmal versuchen“, danach die Liste", async () => {
  let fail = true;
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/sponsors") {
      if (fail) throw { response: { status: 500 } };
      return { data: ACTIVE };
    }
    return { data: [] };
  });
  render(<MemoryRouter><SponsorsPage /></MemoryRouter>);
  expect(await screen.findByTestId("public-error-state")).toBeInTheDocument();
  expect(screen.queryByText("Bald hier")).toBeNull();
  fail = false;
  fireEvent.click(screen.getByTestId("public-error-retry"));
  expect(await screen.findByTestId("sponsor-since-a")).toBeInTheDocument();
  expect(screen.queryByTestId("public-error-state")).toBeNull();
});
