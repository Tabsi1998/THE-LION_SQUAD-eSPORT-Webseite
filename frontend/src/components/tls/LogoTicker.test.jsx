import { act, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Das gemeinsame Logo-Laufband (#968): ab `minForMarquee` Logos läuft es nahtlos (zwei Gruppen, die zweite
// nur Deko), darunter stehen die Logos; interne Ziele sind Router-Links, externe öffnen neu.

vi.mock("@/lib/api", () => ({ resolveMediaUrl: (value) => value || "" }));
vi.mock("@/components/tls/SmartLogo", () => ({ SmartLogo: ({ alt, className }) => <img alt={alt} className={className} /> }));

const { LogoTicker, marqueeDuration } = await import("./LogoTicker");

const ITEMS = [
  { key: "a", name: "Alpha", logo_url: "/uploads/a.png", href: "https://alpha.test" },
  { key: "b", name: "Beta", logo_url: "/uploads/b.png", to: "/partners/beta" },
  { key: "c", name: "Gamma", logo_url: "/uploads/c.png" },
];

test("läuft ab drei Logos: zwei Gruppen mit je einer Runde, die zweite ohne Tab-Stopp, Tempo aus der Anzahl", () => {
  render(<MemoryRouter><LogoTicker items={ITEMS} boxClassFor={() => "h-10 w-40"} secondsPerItem={5} minSeconds={10} testId="band" /></MemoryRouter>);
  const band = screen.getByTestId("band");
  expect(band).toHaveAttribute("data-marquee", "1");
  const track = band.firstChild;
  expect(track).toHaveClass("tls-logo-ticker__track");
  expect(track.style.getPropertyValue("--tls-logo-ticker-speed")).toBe("15s");
  // Keine Auffüll-Runden (TAB-745): eine Runde plus die nahtlose Kopie.
  expect(screen.getAllByTitle("Alpha")).toHaveLength(2);
  const [first, hidden] = screen.getAllByTitle("Alpha");
  expect(first).toHaveAttribute("href", "https://alpha.test");
  expect(first).toHaveAttribute("target", "_blank");
  // Das Logo füllt den Kasten - auch eine kleine Vorlage wächst mit.
  expect(first.querySelector("img")).toHaveClass("w-full", "h-full", "object-contain");
  expect(hidden).toHaveAttribute("tabindex", "-1");
  expect(screen.getAllByTitle("Beta")[0]).toHaveAttribute("href", "/partners/beta");
  expect(screen.getAllByTitle("Beta")[0]).not.toHaveAttribute("target");
  expect(screen.getAllByTitle("Gamma")[0]).not.toHaveAttribute("href");
});

// TAB-745: Raiffeisen stand im Footer-Band zweimal nebeneinander - das Band füllte 5 Logos auf 15 auf. Jetzt gilt:
// Seit 28.12.2026 gilt wieder: Das Band ist endlos und lückenlos, Logos dürfen sich auf breiten Bildschirmen wiederholen.
function fakeLayout({ bandWidth, logoWidth, gap }) {
  const spies = [
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockImplementation(function clientWidth() {
      if (this.dataset?.testid !== "band") return 0;
      return typeof bandWidth === "function" ? bandWidth() : bandWidth;
    }),
    vi.spyOn(HTMLElement.prototype, "offsetWidth", "get").mockImplementation(function offsetWidth() {
      return this.title ? logoWidth : 0;
    }),
  ];
  const style = window.getComputedStyle;
  spies.push(vi.spyOn(window, "getComputedStyle").mockImplementation((element) => {
    const result = style(element);
    return { ...result, columnGap: `${gap}px`, getPropertyValue: (name) => result.getPropertyValue(name) };
  }));
  return () => spies.forEach((spy) => spy.mockRestore());
}

test("passen alle Logos in die Breite, wiederholt sich die Runde, bis das Band gefüllt ist - gleiches Tempo", () => {
  const restore = fakeLayout({ bandWidth: 1920, logoWidth: 200, gap: 48 });
  try {
    render(<MemoryRouter><LogoTicker items={ITEMS} boxClassFor={() => "h-10 w-40"} secondsPerItem={10} testId="band" /></MemoryRouter>);
    const band = screen.getByTestId("band");
    expect(band).toHaveAttribute("data-marquee", "1");
    const [round, copy] = band.firstChild.children;
    // Eine Runde ist mit Abstand 744 px breit: dreimal füllt sie 1920 px, und statt 30 s dauert sie 90 s.
    expect(round.children).toHaveLength(9);
    expect(copy.children).toHaveLength(9);
    expect(band.firstChild.style.getPropertyValue("--tls-logo-ticker-speed")).toBe("90s");
    // Die Wiederholungen sind Deko: drei Logos bleiben drei Tab-Stopps.
    expect([...band.querySelectorAll("a")].filter((link) => link.getAttribute("tabindex") !== "-1")).toHaveLength(3);
  } finally {
    restore();
  }
});

test("mit „Bewegung reduzieren“ stehen die Logos zentriert, wenn alle hineinpassen - jedes genau einmal", () => {
  const original = window.matchMedia;
  window.matchMedia = (query) => ({ matches: query.includes("reduce"), addEventListener() {}, removeEventListener() {} });
  const restore = fakeLayout({ bandWidth: 1920, logoWidth: 200, gap: 48 });
  try {
    render(<MemoryRouter><LogoTicker items={ITEMS} boxClassFor={() => "h-10 w-40"} testId="band" /></MemoryRouter>);
    const band = screen.getByTestId("band");
    expect(band).toHaveAttribute("data-marquee", "0");
    expect(band.firstChild).toHaveClass("justify-center");
    for (const name of ["Alpha", "Beta", "Gamma"]) expect(screen.getAllByTitle(name)).toHaveLength(1);
  } finally {
    restore();
    window.matchMedia = original;
  }
});

test("ist die Runde breiter als das Band, läuft sie einmal plus Kopie", () => {
  const restore = fakeLayout({ bandWidth: 500, logoWidth: 200, gap: 48 });
  try {
    render(<MemoryRouter><LogoTicker items={ITEMS} boxClassFor={() => "h-10 w-40"} testId="band" /></MemoryRouter>);
    expect(screen.getByTestId("band")).toHaveAttribute("data-marquee", "1");
    expect(screen.getAllByTitle("Alpha")).toHaveLength(2);
    expect(screen.getByTestId("band").firstChild.firstChild.children).toHaveLength(3);
  } finally {
    restore();
  }
});

test("wird das Fenster breiter, füllt das Band weiter auf", () => {
  let observed = null;
  const original = window.ResizeObserver;
  window.ResizeObserver = class {
    constructor(callback) { observed = callback; }
    observe() {}
    disconnect() {}
  };
  let width = 500;
  const restore = fakeLayout({ bandWidth: () => width, logoWidth: 200, gap: 48 });
  try {
    render(<MemoryRouter><LogoTicker items={ITEMS} boxClassFor={() => "h-10 w-40"} testId="band" /></MemoryRouter>);
    expect(screen.getByTestId("band")).toHaveAttribute("data-marquee", "1");
    width = 1920;
    act(() => observed([]));
    expect(screen.getByTestId("band")).toHaveAttribute("data-marquee", "1");
    expect(screen.getByTestId("band").firstChild.firstChild.children).toHaveLength(9);
  } finally {
    restore();
    window.ResizeObserver = original;
  }
});

test("unter der Mindestzahl stehen die Logos zentriert, nichts läuft, nichts doppelt", () => {
  render(<MemoryRouter><LogoTicker items={ITEMS.slice(0, 2)} boxClassFor={() => "h-10 w-40"} minForMarquee={3} testId="band" /></MemoryRouter>);
  const band = screen.getByTestId("band");
  expect(band).toHaveAttribute("data-marquee", "0");
  expect(band.firstChild).not.toHaveClass("tls-logo-ticker__track");
  expect(band.firstChild).toHaveClass("justify-center");
  expect(screen.getAllByTitle("Alpha")).toHaveLength(1);
});

test("rückwärts bekommt das Band die Rückwärts-Klasse", () => {
  render(<MemoryRouter><LogoTicker items={ITEMS} boxClassFor={() => "h-10 w-40"} reverse testId="band" /></MemoryRouter>);
  expect(screen.getByTestId("band").firstChild).toHaveClass("tls-logo-ticker__track--reverse");
});

test("marqueeDuration: Sekunden je Logo mal Anzahl, nie unter der Untergrenze", () => {
  expect(marqueeDuration(3, 5, 20)).toBe(20);
  expect(marqueeDuration(20, 5, 20)).toBe(100);
});

// F12 (#937): drei Logos sind drei Ziele. Die nahtlose Kopie ist Deko.
test("jedes Logo ist genau einmal per Tab erreichbar und wird genau einmal vorgelesen", () => {
  render(<MemoryRouter><LogoTicker items={ITEMS} boxClassFor={() => "h-10 w-40"} testId="band" /></MemoryRouter>);
  expect(screen.getAllByTitle("Alpha")).toHaveLength(2);
  const reachable = [...screen.getByTestId("band").querySelectorAll("a")].filter((link) => link.getAttribute("tabindex") !== "-1");
  expect(reachable.map((link) => link.title)).toEqual(["Alpha", "Beta", "Gamma"]);
  reachable.forEach((link) => expect(link).not.toHaveAttribute("aria-hidden"));
  // Was nicht erreichbar ist, ist auch für Vorleseprogramme Deko.
  expect(screen.getAllByRole("link").map((link) => link.title)).toEqual(["Alpha", "Beta"]);
});
