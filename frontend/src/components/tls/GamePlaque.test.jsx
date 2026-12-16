import { render, screen } from "@testing-library/react";
import { GamePlaque, GamePlaquePill } from "./GamePlaque";

// Spiel-Plakette (#1317): Kürzel auf der Farbe, voller Name für Vorleseprogramme, vier Größen.
const MK = { id: "g-mk", name: "Mario Kart 8", short_name: "MK8", plaque_color: "#E60012" };

test.each([20, 24, 34, 44])("Größe %i px", (size) => {
  render(<GamePlaque game={MK} size={size} testId="plaque" />);
  const plaque = screen.getByTestId("plaque");
  expect(plaque).toHaveAttribute("data-size", String(size));
  expect(plaque.style.height).toBe(`${size}px`);
  expect(plaque.style.borderRadius).toBe("6px");
});

test("Kürzel sichtbar, Name für Vorleseprogramme, Farbe als Verlauf", () => {
  render(<GamePlaque game={MK} testId="plaque" />);
  const plaque = screen.getByRole("img", { name: "Mario Kart 8" });
  expect(plaque).toHaveTextContent("MK8");
  expect(plaque).toHaveAttribute("data-color", "#E60012");
  expect(plaque.style.background).toContain("linear-gradient(135deg");
});

test("ohne Kürzel die Anfangsbuchstaben", () => {
  render(<GamePlaque game={{ id: "g-rl", name: "Rocket League" }} testId="plaque" />);
  expect(screen.getByTestId("plaque")).toHaveTextContent("RL");
});

test("auf heller Farbe dunkle Schrift", () => {
  render(<GamePlaque game={{ name: "Hell", plaque_color: "#FFD200" }} testId="plaque" />);
  expect(screen.getByTestId("plaque")).toHaveAttribute("data-ink", "dark");
});

test("ohne Spiel nichts; in der Pille steht der Name als Text", () => {
  const { container } = render(<GamePlaque game={null} />);
  expect(container).toBeEmptyDOMElement();
  render(<GamePlaquePill game={MK} testId="pill" />);
  expect(screen.getByTestId("pill")).toHaveTextContent("MK8Mario Kart 8");
  expect(screen.queryByRole("img")).toBeNull();
});
