import { render, screen } from "@testing-library/react";
import { DateTile, dateTileKind } from "./DateTile";
import { KIND_COLORS_DARK } from "@/lib/categoryColors";

// Datums-Kachel (#1318): Kopf in der Farbe der Art, Tag, Monat; vorgelesen wird das ganze Datum.
const NOW = new Date("2026-11-20T10:00:00Z");

test("ein Tag: Wochentag, Tag, Monat - vorgelesen „Montag, 30. November“", () => {
  render(<DateTile start="2026-11-30T09:00:00Z" kind="tournament" now={NOW} testId="tile" />);
  const tile = screen.getByTestId("tile");
  expect(tile.tagName).toBe("TIME");
  expect(tile).toHaveAttribute("datetime", "2026-11-30");
  expect(tile).toHaveClass("tls-date-tile", "tls-date-tile--md");
  expect(tile.style.getPropertyValue("--tls-date-tile-head")).toBe(KIND_COLORS_DARK.tournament);
  expect(tile.querySelector(".tls-date-tile__head")).toHaveTextContent("Mo");
  expect(tile.querySelector(".tls-date-tile__day")).toHaveTextContent("30");
  expect(tile.querySelector(".tls-date-tile__month")).toHaveTextContent("Nov");
  expect(tile.querySelector(".sr-only")).toHaveTextContent("Montag, 30. November");
  for (const part of tile.querySelectorAll(".tls-date-tile__head, .tls-date-tile__day, .tls-date-tile__month")) {
    expect(part).toHaveAttribute("aria-hidden", "true");
  }
});

test("mehrtägig über die Monatsgrenze: „30.–2.“ und beide Monate", () => {
  render(<DateTile start="2026-11-30T09:00:00Z" end="2026-12-02T16:00:00Z" kind="event" now={NOW} testId="tile" />);
  const tile = screen.getByTestId("tile");
  expect(tile).toHaveAttribute("data-multi", "1");
  expect(tile.querySelector(".tls-date-tile__day")).toHaveTextContent("30.–2.");
  expect(tile.querySelector(".tls-date-tile__month")).toHaveTextContent("Nov–Dez");
  expect(tile.querySelector(".sr-only")).toHaveTextContent("Montag, 30. November bis Mittwoch, 2. Dezember");
});

test("heute: Kopf „heute“ statt Wochentag", () => {
  render(<DateTile start="2026-11-20T18:00:00Z" kind="club" now={NOW} testId="tile" size="lg" />);
  const tile = screen.getByTestId("tile");
  expect(tile).toHaveClass("tls-date-tile--lg");
  expect(tile).toHaveAttribute("data-today", "1");
  expect(tile.querySelector(".tls-date-tile__head")).toHaveTextContent("heute");
});

test("Wiener Zeit um Mitternacht: 23:30 UTC ist in Wien schon Samstag", () => {
  render(<DateTile start="2026-11-20T23:30:00Z" now={NOW} testId="tile" />);
  const tile = screen.getByTestId("tile");
  expect(tile).toHaveAttribute("datetime", "2026-11-21");
  expect(tile.querySelector(".tls-date-tile__head")).toHaveTextContent("Sa");
  expect(tile.querySelector(".tls-date-tile__day")).toHaveTextContent("21");
});

test("Art: Liga als Turnier, Unbekanntes als Event; ohne Datum keine Kachel; unbekannte Größe wird mittel", () => {
  expect(dateTileKind("league")).toBe("tournament");
  expect(dateTileKind("fastlap")).toBe("fastlap");
  expect(dateTileKind("news")).toBe("event");
  const { container } = render(<DateTile start="" now={NOW} />);
  expect(container).toBeEmptyDOMElement();
  render(<DateTile start="2026-11-30" size="xl" now={NOW} testId="tile" />);
  expect(screen.getByTestId("tile")).toHaveClass("tls-date-tile--md");
});
