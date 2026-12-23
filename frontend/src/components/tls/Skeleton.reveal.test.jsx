import { readFileSync } from "node:fs";
import path from "node:path";
import { act, render, screen } from "@testing-library/react";
import { useEffect, useState } from "react";
import { SkeletonCards, SkeletonImage, SkeletonReveal } from "./Skeleton";

// #1679: Laden ohne Springen. Das Skelett hält die Fläche frei, der Inhalt blendet nur über die Deckkraft ein, der
// Schimmer läuft nur per transform - und mit „Bewegung reduzieren“ steht alles still.

const css = readFileSync(path.join(process.cwd(), "src/index.css"), "utf8").replace(/\r\n/g, "\n");

function keyframes(name) {
  const start = css.indexOf(`@keyframes ${name} {`);
  expect(start).toBeGreaterThan(-1);
  return css.slice(start, css.indexOf("\n}", start) + 2);
}

test("Bild-Platzhalter hält das Seitenverhältnis des Bildes frei", () => {
  render(
    <>
      <SkeletonImage label="Lade Titelbild" />
      <SkeletonImage ratio="square" label="Lade Avatar" />
      <SkeletonImage ratio="gibt-es-nicht" label="Lade Rest" />
    </>,
  );
  const bone = (name) => screen.getByRole("status", { name }).querySelector(".tls-skeleton");
  expect(bone("Lade Titelbild")).toHaveClass("aspect-video", "w-full");
  expect(bone("Lade Avatar")).toHaveClass("aspect-square");
  expect(bone("Lade Rest")).toHaveClass("aspect-video");
});

function SlowPage({ delay, result }) {
  const [state, setState] = useState("loading");
  useEffect(() => {
    const timer = setTimeout(() => setState(result), delay);
    return () => clearTimeout(timer);
  }, [delay, result]);
  if (state === "error") return <p role="alert">Konnte nicht laden</p>;
  return (
    <SkeletonReveal loading={state === "loading"} fallback={<SkeletonCards count={2} label="Lade Termine" />}>
      {state === "empty" ? <p>Keine Termine</p> : <p>Sommerturnier</p>}
    </SkeletonReveal>
  );
}

test("langsame Verbindung: das Skelett steht bis zur Antwort, dann blendet der Inhalt ein - nie leer dazwischen", () => {
  vi.useFakeTimers();
  try {
    render(<SlowPage delay={30000} result="data" />);
    // 0,1 s, 2,1 s, 17,1 s, 29,1 s: immer noch das Skelett, kein Inhalt und kein „leer“.
    for (const step of [100, 2000, 15000, 12000]) {
      act(() => vi.advanceTimersByTime(step));
      expect(screen.getByRole("status", { name: "Lade Termine" })).toHaveAttribute("aria-busy", "true");
      expect(screen.queryByText("Sommerturnier")).toBeNull();
      expect(screen.queryByText("Keine Termine")).toBeNull();
    }
    act(() => vi.advanceTimersByTime(1000));
    expect(screen.queryByRole("status", { name: "Lade Termine" })).toBeNull();
    expect(screen.getByText("Sommerturnier").closest("[data-testid='skeleton-reveal']")).toHaveClass("tls-content-enter");
  } finally {
    vi.useRealTimers();
  }
});

test("Fehler und Leerzustand bleiben vom Laden getrennt", () => {
  vi.useFakeTimers();
  try {
    const { unmount } = render(<SlowPage delay={5000} result="error" />);
    expect(screen.queryByRole("alert")).toBeNull();
    act(() => vi.advanceTimersByTime(5000));
    expect(screen.getByRole("alert")).toHaveTextContent("Konnte nicht laden");
    expect(screen.queryByRole("status", { name: "Lade Termine" })).toBeNull();
    unmount();

    render(<SlowPage delay={5000} result="empty" />);
    expect(screen.queryByText("Keine Termine")).toBeNull();
    act(() => vi.advanceTimersByTime(5000));
    expect(screen.getByText("Keine Termine")).toBeInTheDocument();
    expect(screen.queryByRole("status", { name: "Lade Termine" })).toBeNull();
  } finally {
    vi.useRealTimers();
  }
});

test("Schimmer und Einblenden bewegen nur transform und opacity - nichts, was Layout oder Neuzeichnen braucht", () => {
  expect(css).toMatch(/\.tls-skeleton::after \{[^}]*animation: tls-skeleton-shimmer/);
  expect(css).toMatch(/\.tls-content-enter \{ animation: tls-content-enter /);
  const shimmer = keyframes("tls-skeleton-shimmer");
  const enter = keyframes("tls-content-enter");
  for (const frames of [shimmer, enter]) {
    const props = [...frames.matchAll(/\{ ([a-z-]+):/g)].map((match) => match[1]);
    expect(props.length).toBeGreaterThan(0);
    for (const prop of props) expect(["transform", "opacity"]).toContain(prop);
  }
  // Das Einblenden hat keinen Weg - der Inhalt steht gleich an seinem Platz.
  expect(enter).not.toContain("transform");
});

test("mit „Bewegung reduzieren“ fehlt der Schimmer und der Inhalt steht sofort da", () => {
  const reduced = css.split("@media (prefers-reduced-motion: reduce)").slice(1).join("\n");
  expect(reduced).toMatch(/\.tls-skeleton::after \{ animation: none !important; display: none; \}/);
  expect(reduced).toMatch(/\.tls-content-enter[^{]*\{ animation: none !important; \}/);
});
