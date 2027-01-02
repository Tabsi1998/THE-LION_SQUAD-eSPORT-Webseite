import { fireEvent, render, screen } from "@testing-library/react";
import { Avatar } from "./Avatar";

test("ohne Foto zwei Buchstaben in der Farbe des Kontos", () => {
  render(<Avatar id="u1" name="Neon Falke" size={24} testId="a" />);
  const letters = screen.getByTestId("a-initials");
  expect(letters).toHaveTextContent("NF");
  expect(letters).toHaveAttribute("data-tone", "tuerkis");
  expect(screen.getByTestId("a")).toHaveStyle({ "--tls-avatar-size": "24px" });
  expect(screen.queryByTestId("a-crown")).toBeNull();
});

test("mit Foto das Bild in passender Größe, rund", () => {
  const { container } = render(<Avatar id="u1" name="Neon Falke" src="/api/static/uploads/a.webp" size={40} alt="Neon Falke" testId="a" />);
  const img = container.querySelector("img");
  expect(img).toHaveAttribute("sizes", "40px");
  expect(img.className).toContain("rounded-full");
  expect(screen.queryByTestId("a-initials")).toBeNull();
});

test("lädt das Foto nicht, stehen die Buchstaben da", () => {
  const { container } = render(<Avatar id="u2" name="Kiwi" src="/api/static/uploads/kaputt.webp" size={32} testId="a" />);
  fireEvent.error(container.querySelector("img"));
  expect(screen.getByTestId("a-initials")).toHaveTextContent("KI");
});

test("Vereinsmitglieder tragen die kleine Krone, andere nicht", () => {
  const { rerender } = render(<Avatar id="u3" name="Morgenrot" member testId="a" />);
  expect(screen.getByTestId("a-crown")).toHaveTextContent("Vereinsmitglied");
  rerender(<Avatar id="u3" name="Morgenrot" testId="a" />);
  expect(screen.queryByTestId("a-crown")).toBeNull();
});

test("fill füllt die Fläche, ohne feste Größe", () => {
  render(<Avatar id="u4" name="Luna" fill size={92} testId="a" />);
  expect(screen.getByTestId("a").className).toContain("tls-avatar--fill");
  expect(screen.getByTestId("a").style.getPropertyValue("--tls-avatar-size")).toBe("");
});

test("Fotos laden verzögert, oben im Bild sofort", () => {
  const { container, rerender } = render(<Avatar id="u1" name="Neon Falke" src="/api/static/uploads/a.webp" size={40} />);
  expect(container.querySelector("img")).toHaveAttribute("loading", "lazy");
  rerender(<Avatar id="u1" name="Neon Falke" src="/api/static/uploads/a.webp" fill size={285} priority />);
  expect(container.querySelector("img")).toHaveAttribute("loading", "eager");
  rerender(<Avatar id="u1" name="Neon Falke" src="/api/static/uploads/a.webp" size={40} loading="eager" />);
  expect(container.querySelector("img")).toHaveAttribute("loading", "eager");
});
