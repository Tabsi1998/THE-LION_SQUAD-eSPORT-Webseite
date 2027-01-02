import React from "react";
import { StyleSheet } from "react-native";
import { render, screen } from "@testing-library/react-native";
import { DateTile } from "./DateTile";
import { kindColorsDark, surfaces } from "../theme";

// Datums-Kachel (#1318): Kopf in der dunklen Farbe der Art, Tag groß, Monat klein; Vorlesehilfen hören das ganze Datum.

const NOW = new Date("2026-11-20T10:00:00Z");
const flat = (id: string) => StyleSheet.flatten(screen.getByTestId(id).props.style);

test("ein Tag: Wochentag, Tag und Monat, vorgelesen als ganzes Datum", async () => {
  await render(<DateTile start="2026-11-30T09:00:00Z" kind="tournament" now={NOW} testID="tile" />);
  expect(screen.getByTestId("tile")).toHaveTextContent("Mo30Nov");
  expect(screen.getByLabelText("Montag, 30. November")).toBeTruthy();
  expect(flat("tile-head").backgroundColor).toBe(kindColorsDark.tournament);
  expect(flat("tile")).toMatchObject({ width: 52, backgroundColor: surfaces.s3, borderWidth: 1 });
  expect(flat("tile-day").fontSize).toBe(24);
});

test("mehrtägig über die Monatsgrenze: „30.–2.“ und beide Monate, kleinere Ziffern", async () => {
  await render(<DateTile start="2026-11-30T09:00:00Z" end="2026-12-02T16:00:00Z" kind="event" now={NOW} testID="tile" />);
  expect(screen.getByTestId("tile")).toHaveTextContent("Mo30.–2.Nov–Dez");
  expect(screen.getByLabelText("Montag, 30. November bis Mittwoch, 2. Dezember")).toBeTruthy();
  expect(flat("tile-day").fontSize).toBe(13);
  expect(flat("tile-head").backgroundColor).toBe(kindColorsDark.event);
});

test("heute: Kopf „heute“; Wiener Mitternacht zählt", async () => {
  await render(<DateTile start="2026-11-20T22:59:00Z" kind="club" now={NOW} testID="tile" />);
  expect(screen.getByTestId("tile")).toHaveTextContent("heute20Nov");
  expect(flat("tile-head").backgroundColor).toBe(kindColorsDark.club);
  await render(<DateTile start="2026-11-20T23:30:00Z" kind="fastlap" now={NOW} testID="next" />);
  expect(screen.getByTestId("next")).toHaveTextContent("Sa21Nov");
});

test("Größen 44 und 64, eine Liga färbt wie ein Turnier", async () => {
  await render(<DateTile start="2026-11-30" size="sm" kind="league" now={NOW} testID="tile" />);
  expect(flat("tile").width).toBe(44);
  expect(flat("tile-head").backgroundColor).toBe(kindColorsDark.tournament);
  await render(<DateTile start="2026-11-30" size="lg" now={NOW} testID="big" />);
  expect(flat("big").width).toBe(64);
});

test("in einer Karte, die selbst vorliest, still; ohne Datum nichts", async () => {
  await render(<DateTile start="2026-11-30" decorative now={NOW} testID="tile" />);
  expect(screen.queryByLabelText("Montag, 30. November")).toBeNull();
  expect(screen.getByTestId("tile", { includeHiddenElements: true }).props.importantForAccessibility).toBe("no-hide-descendants");
  await render(<DateTile start="2026-02-30" now={NOW} testID="none" />);
  expect(screen.queryByTestId("none")).toBeNull();
});
