import { readFileSync } from "node:fs";
import path from "node:path";
import { render, screen } from "@testing-library/react";
import { LikePop, SavedCheck, Shake } from "./index";

// Mikro-Rückmeldung (#1680): Haken nach dem Speichern, Like springt einmal, Fehler schüttelt - nie beim ersten Zeichnen,
// mit „Bewegung reduzieren“ sofort der Endzustand ohne Bewegung.

function reduceMotion() {
  const original = window.matchMedia;
  Object.defineProperty(window, "matchMedia", { configurable: true, writable: true, value: () => ({ matches: true, addEventListener() {}, removeEventListener() {} }) });
  return () => {
    if (original) window.matchMedia = original;
    else delete window.matchMedia;
  };
}

const css = readFileSync(path.join(process.cwd(), "src/index.css"), "utf8").replace(/\r\n/g, "\n");

describe("SavedCheck", () => {
  test("zeichnet sich nach dem Speichern, nicht beim ersten Zeichnen; neuer `trigger` spielt neu", () => {
    const { rerender } = render(<SavedCheck trigger="10:00" data-testid="ok" />);
    expect(screen.getByTestId("ok")).not.toHaveAttribute("data-play");
    expect(screen.getByRole("status")).toHaveTextContent("Gespeichert");
    rerender(<SavedCheck trigger="10:01" data-testid="ok" />);
    expect(screen.getByTestId("ok")).toHaveAttribute("data-play", "on");
    rerender(<SavedCheck trigger="10:02" data-testid="ok" />);
    expect(screen.getByTestId("ok")).toHaveAttribute("data-play", "again");
  });

  test("ein leerer `trigger` (\"\") spielt nicht", () => {
    const { rerender } = render(<SavedCheck trigger={null} data-testid="ok" />);
    rerender(<SavedCheck trigger="" data-testid="ok" />);
    expect(screen.getByTestId("ok")).not.toHaveAttribute("data-play");
  });

  test("ohne `trigger` spielt das Einschalten von `saved`; aus zeigt keinen Haken", () => {
    const { rerender, container } = render(<SavedCheck saved={false} />);
    expect(container.querySelector("svg")).toBeNull();
    rerender(<SavedCheck saved label="Profil gespeichert" />);
    expect(container.querySelector(".tls-saved-check")).toHaveAttribute("data-play", "on");
    expect(screen.getByRole("status")).toHaveTextContent("Profil gespeichert");
  });

  test("ein Anstoß bei `saved` aus spielt nichts nach, wenn der Haken später ohne neuen Anstoß erscheint", () => {
    const { rerender, container } = render(<SavedCheck saved trigger={1} />);
    rerender(<SavedCheck saved trigger={2} />);
    expect(container.querySelector(".tls-saved-check")).toHaveAttribute("data-play", "on");
    rerender(<SavedCheck saved={false} trigger={3} />);
    rerender(<SavedCheck saved trigger={3} />);
    expect(container.querySelector(".tls-saved-check")).not.toHaveAttribute("data-play");
    rerender(<SavedCheck saved trigger={4} />);
    expect(container.querySelector(".tls-saved-check")).toHaveAttribute("data-play", "on");
  });

  test("jedes Speichern setzt den Text der Live-Region neu ein - so sagt der Screenreader es wieder an", () => {
    const { rerender } = render(<SavedCheck trigger={1} />);
    const first = screen.getByText("Gespeichert");
    rerender(<SavedCheck trigger={2} />);
    const second = screen.getByText("Gespeichert");
    expect(second).not.toBe(first);
    expect(screen.getByRole("status")).toContainElement(second);
  });

  test("„Bewegung reduzieren“: der Haken steht sofort da, ohne Animation", () => {
    const restore = reduceMotion();
    try {
      const { rerender, container } = render(<SavedCheck saved={false} />);
      rerender(<SavedCheck saved />);
      expect(container.querySelector(".tls-saved-check")).not.toHaveAttribute("data-play");
      expect(container.querySelector(".tls-saved-check-mark")).toBeInTheDocument();
    } finally {
      restore();
    }
  });
});

describe("LikePop", () => {
  test("springt einmal beim Einschalten, nicht beim Zurücknehmen", () => {
    const { rerender } = render(<LikePop active={false} data-testid="like">♥</LikePop>);
    expect(screen.getByTestId("like")).not.toHaveAttribute("data-pop");
    rerender(<LikePop active data-testid="like">♥</LikePop>);
    expect(screen.getByTestId("like")).toHaveAttribute("data-pop", "on");
    rerender(<LikePop active={false} data-testid="like">♥</LikePop>);
    expect(screen.getByTestId("like")).not.toHaveAttribute("data-pop");
    rerender(<LikePop active data-testid="like">♥</LikePop>);
    expect(screen.getByTestId("like")).toHaveAttribute("data-pop", "again");
  });

  test("schon gelikt beim Laden: kein Sprung; „Bewegung reduzieren“: nie", () => {
    render(<LikePop active data-testid="geladen">♥</LikePop>);
    expect(screen.getByTestId("geladen")).not.toHaveAttribute("data-pop");
    const restore = reduceMotion();
    try {
      const { rerender } = render(<LikePop active={false} data-testid="still">♥</LikePop>);
      rerender(<LikePop active data-testid="still">♥</LikePop>);
      expect(screen.getByTestId("still")).not.toHaveAttribute("data-pop");
    } finally {
      restore();
    }
  });
});

describe("Shake", () => {
  test("schüttelt bei einem neuen Fehler, nicht ohne Fehler; derselbe Fehler nach Korrektur schüttelt wieder", () => {
    const { rerender } = render(<Shake trigger={null} data-testid="feld"><input aria-label="Name" /></Shake>);
    expect(screen.getByTestId("feld")).not.toHaveAttribute("data-shake");
    rerender(<Shake trigger="Pflichtfeld" data-testid="feld"><input aria-label="Name" /></Shake>);
    expect(screen.getByTestId("feld")).toHaveAttribute("data-shake", "on");
    rerender(<Shake trigger="" data-testid="feld"><input aria-label="Name" /></Shake>);
    expect(screen.getByTestId("feld")).not.toHaveAttribute("data-shake");
    rerender(<Shake trigger="Pflichtfeld" data-testid="feld"><input aria-label="Name" /></Shake>);
    expect(screen.getByTestId("feld")).toHaveAttribute("data-shake", "again");
  });

  test("ein Fehlerzähler, der auf 0 zurückfällt, schüttelt nicht; der nächste Fehler schon", () => {
    const { rerender } = render(<Shake trigger={0} data-testid="feld" />);
    rerender(<Shake trigger={1} data-testid="feld" />);
    expect(screen.getByTestId("feld")).toHaveAttribute("data-shake", "on");
    rerender(<Shake trigger={0} data-testid="feld" />);
    expect(screen.getByTestId("feld")).not.toHaveAttribute("data-shake");
    rerender(<Shake trigger={1} data-testid="feld" />);
    expect(screen.getByTestId("feld")).toHaveAttribute("data-shake", "again");
  });

  test("ein Fehler schon beim ersten Zeichnen schüttelt nicht; „Bewegung reduzieren“: nie", () => {
    render(<Shake trigger="Fehler" data-testid="alt" />);
    expect(screen.getByTestId("alt")).not.toHaveAttribute("data-shake");
    const restore = reduceMotion();
    try {
      const { rerender } = render(<Shake trigger={null} data-testid="still" />);
      rerender(<Shake trigger="Fehler" data-testid="still" />);
      expect(screen.getByTestId("still")).not.toHaveAttribute("data-shake");
    } finally {
      restore();
    }
  });
});

test("CSS: nur Verschieben, Skalieren und Deckkraft (plus Strich des Hakens), mit „Bewegung reduzieren“ keine Animation", () => {
  const block = css.slice(css.indexOf("/* Mikro-Rückmeldung (#1680"), css.indexOf("@media (prefers-reduced-motion: reduce)", css.indexOf("/* Mikro-Rückmeldung (#1680")));
  // Jede @keyframes-Regel bis zur passenden schließenden Klammer.
  const frames = block.split("@keyframes ").slice(1).map((part) => {
    let depth = 0;
    for (let i = 0; i < part.length; i += 1) {
      if (part[i] === "{") depth += 1;
      if (part[i] === "}" && --depth === 0) return part.slice(0, i);
    }
    return part;
  });
  expect(frames.length).toBe(8);
  for (const frame of frames) {
    const props = [...frame.matchAll(/([a-z-]+):/g)].map((match) => match[1]);
    for (const prop of props) expect(["opacity", "transform", "stroke-dashoffset"]).toContain(prop);
  }
  expect(block).not.toMatch(/\d+ms|\d\.\d+s/);
  const reduced = css.match(/\n {2}(\.tls-saved-check\[data-play\],[^{]+)\{ animation: none; \}/);
  expect(reduced).not.toBeNull();
  for (const selector of ['.tls-saved-check[data-play]', '.tls-saved-check[data-play="again"]', ".tls-saved-check[data-play] .tls-saved-check-mark",
    '.tls-saved-check[data-play="again"] .tls-saved-check-mark', ".tls-like-pop[data-pop]", ".tls-shake[data-shake]"]) {
    expect(reduced[1].split(",").map((part) => part.trim())).toContain(selector);
  }
});
