import React from "react";
import { AccessibilityInfo, StyleSheet } from "react-native";
import { render, screen, waitFor } from "@testing-library/react-native";
import { CARD_CHIP, CARD_FONT_SCALE, CARD_RATIO, cardNumberLine, MemberCardArt, validLine } from "./MemberCardArt";

// Die Mitgliedskarte wie im Web (#1335): schwarz mit Gold, Name, Nummer mit Jahr, Art und „gültig bis“; das Logo in Gold;
// der Lichtlauf nur ohne „Bewegung reduzieren“.

afterEach(() => jest.restoreAllMocks());

test("Name, Nummer, Art und gültig bis auf der Karte; Logo in Gold", async () => {
  await render(<MemberCardArt name="LunaByte" number="TLS-031" since="2024-03-01" typeLabel="Ordentliches Mitglied" validUntil="2026-12-31" />);
  expect(screen.getByTestId("member-card-art-name")).toHaveTextContent("LunaByte");
  expect(screen.getByText("Nr. TLS-031 · seit 2024")).toBeTruthy();
  expect(screen.getByText("Ordentliches Mitglied · gültig bis 31.12.2026")).toBeTruthy();
  expect(screen.getByTestId("member-card-art-logo").props.style).toEqual(expect.objectContaining({ tintColor: "#FFD700" }));
  expect(screen.getByTestId("member-card-art").props.accessibilityLabel).toBe("Mitgliedskarte LunaByte, Nr. TLS-031 · seit 2024, Ordentliches Mitglied · gültig bis 31.12.2026");
});

test("mit „Bewegung reduzieren“ kein Lichtlauf", async () => {
  jest.spyOn(AccessibilityInfo, "isReduceMotionEnabled").mockResolvedValue(true);
  await render(<MemberCardArt name="Dein Name" number="0042" />);
  await waitFor(() => expect(screen.queryByTestId("member-card-art-shine")).toBeNull());
});

test("Hilfsfunktionen", () => {
  expect(cardNumberLine("0042", 2026)).toBe("Nr. 0042 · seit 2026");
  expect(cardNumberLine(null, null)).toBe("");
  expect(validLine("2026-12-31")).toBe("gültig bis 31.12.2026");
  expect(validLine("")).toBe("");
});

test("Nummer und Art wachsen nicht mit der Zeilenhöhe des Fließtexts in den Chip", async () => {
  await render(<MemberCardArt name="Mitglied Abnahme" number="ABN-0001" since="2025-01-01" typeLabel="Ordentliches Mitglied" />);
  const number = screen.getByTestId("member-card-art-number");
  expect(number.props.numberOfLines).toBe(1);
  expect(number.props.adjustsFontSizeToFit).toBe(true);
  // Vor dem Messen rechnet die Karte mit 320 breit: 3,5 und 4,6 Hundertstel statt der 24 des Fließtexts.
  const style = StyleSheet.flatten(number.props.style);
  expect(style.fontSize).toBeCloseTo(11.2);
  expect(style.lineHeight).toBeCloseTo(14.72);
  expect(StyleSheet.flatten(screen.getByTestId("member-card-art-meta").props.style).lineHeight).toBeCloseTo(12.48);
});

test("langer Name und lange Art passen auch mit großer Systemschrift unter den Chip", async () => {
  await render(<MemberCardArt name="Maximiliane Musterfrau-Beispielhaus" number="TLS-00031" since="2024-03-01" typeLabel="Außerordentliches Mitglied" validUntil="2026-12-31" />);
  const unit = 320 / 100;
  const card = StyleSheet.flatten(screen.getByTestId("member-card-art").props.style);
  const bodyStyle = StyleSheet.flatten(screen.getByTestId("member-card-art-body").props.style);
  // Platz zwischen Unterkante des Chips und Oberkante des unten verankerten Blocks.
  const room = 320 / CARD_RATIO - bodyStyle.bottom - (CARD_CHIP.top + CARD_CHIP.height) * unit;
  const lines = ["name", "number", "meta"].map((part) => screen.getByTestId(`member-card-art-${part}`));
  let needed = (lines.length - 1) * bodyStyle.gap;
  for (const line of lines) {
    // Jede Zeile bleibt eine Zeile und wächst mit der Systemschrift höchstens bis CARD_FONT_SCALE.
    expect(line.props.numberOfLines).toBe(1);
    expect(line.props.adjustsFontSizeToFit).toBe(true);
    expect(line.props.maxFontSizeMultiplier).toBe(CARD_FONT_SCALE);
    needed += StyleSheet.flatten(line.props.style).lineHeight * line.props.maxFontSizeMultiplier;
  }
  expect(card.aspectRatio).toBe(CARD_RATIO);
  expect(needed).toBeLessThanOrEqual(room);
});

test("Kopf mit Logo und Vereinsname endet über dem Chip", async () => {
  await render(<MemberCardArt name="Dein Name" />);
  const unit = 320 / 100;
  const club = screen.getByTestId("member-card-art-club");
  const head = StyleSheet.flatten(screen.getByTestId("member-card-art-head").props.style);
  const textHeight = 2 * StyleSheet.flatten(club.props.style).lineHeight * club.props.maxFontSizeMultiplier;
  const logoHeight = StyleSheet.flatten(screen.getByTestId("member-card-art-logo").props.style).height;
  expect(head.top + Math.max(textHeight, logoHeight)).toBeLessThanOrEqual(CARD_CHIP.top * unit);
});
