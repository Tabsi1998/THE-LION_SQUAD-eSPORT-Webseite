import { render, screen } from "@testing-library/react";
import { MemoryRouter, Link } from "react-router-dom";
import { FrameCard, Surface } from "./Karten";

// Drei Kartenarten (#1310): Fläche ohne Rahmen und ohne Anheben, Rahmen mit tls-card, Bühne als Zusatz.

test("die Fläche hat keinen Rahmen und hebt sich nicht", () => {
  render(<Surface data-testid="flaeche" className="p-4">Inhalt</Surface>);
  const node = screen.getByTestId("flaeche");
  expect(node.tagName).toBe("DIV");
  expect(node).toHaveClass("tls-surface", "rounded-sm", "bg-surface-2", "p-4");
  expect(node).not.toHaveClass("tls-card");
  expect(node.className).not.toMatch(/(^|\s)border(\s|$)/);
});

test("die Fläche als Bühne und als anderes Element", () => {
  render(<Surface as="section" stage aria-label="Bühne">Wichtig</Surface>);
  const node = screen.getByRole("region", { name: "Bühne" });
  expect(node).toHaveClass("tls-surface", "tls-surface--stage", "bg-gradient-to-br", "from-brand/15");
});

test("der Rahmen hebt sich (tls-card) und trägt 1 px Rahmen; Akzent und Bühne als Zusatz", async () => {
  render(
    <MemoryRouter>
      <FrameCard as={Link} to="/turniere" accent="gold" stage>Zum Turnier</FrameCard>
    </MemoryRouter>,
  );
  const link = screen.getByRole("link", { name: "Zum Turnier" });
  expect(link).toHaveAttribute("href", "/turniere");
  expect(link).toHaveClass("tls-card", "border", "border-white/10", "rounded-sm", "tls-card--gold", "tls-card--stage");
});

test("ohne Zusätze kein leerer Klassenrest", () => {
  render(<FrameCard data-testid="rahmen" />);
  expect(screen.getByTestId("rahmen").className).toBe("tls-card rounded-sm border border-white/10 bg-surface-1");
});
