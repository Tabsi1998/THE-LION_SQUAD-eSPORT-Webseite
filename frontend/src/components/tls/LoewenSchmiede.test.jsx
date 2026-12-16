import { render, screen } from "@testing-library/react";
import { levelFrameConfig } from "./LevelAvatarFrame";
import LoewenSchmiede, { artBox } from "./LoewenSchmiede";

// Rang-Aufstieg mit Schmieden (#2755). jsdom hat kein WebGL - die Bühne fällt auf den CSS-Wechsel zurück.

vi.mock("@/lib/api", () => ({ api: { get: vi.fn(() => Promise.resolve({ data: { crowns: {} } })) } }));

test("Bühne: alter und neuer Rahmen, Name, Rang und ab Level; ohne WebGL der CSS-Wechsel", async () => {
  render(<LoewenSchmiede from={44} to={45}><span>Foto</span></LoewenSchmiede>);
  const stage = screen.getByTestId("loewen-forge");
  expect(stage).toHaveAttribute("data-rank", "10");
  expect(stage).toHaveAttribute("data-from-rank", "9");
  expect(stage).toHaveAttribute("data-duration", "3320");
  expect(stage.style.getPropertyValue("--forge-rc")).toBe("#FF6A2A");
  expect(screen.getByTestId("loewen-forge-name")).toHaveAttribute("aria-label", "Obsidian");
  expect(stage).toHaveTextContent("Rang 10 · ab Level 45");
  expect(stage.querySelectorAll("img")).toHaveLength(2);
  expect(stage.querySelectorAll(".tls-forge__spark")).toHaveLength(22);
  await screen.findByText("Foto");
  await vi.waitFor(() => expect(stage).toHaveAttribute("data-renderer", "css"));
});

test("Löwenkönig: der Name kommt Buchstabe für Buchstabe", () => {
  render(<LoewenSchmiede from={54} to={55} />);
  expect(screen.getByTestId("loewen-forge-name").querySelectorAll("span")).toHaveLength("Löwenkönig".length);
});

test("Bewegung reduzieren: 400 ms Überblendung, keine Funken sichtbar", () => {
  render(<LoewenSchmiede from={24} to={25} reduced />);
  const stage = screen.getByTestId("loewen-forge");
  expect(stage).toHaveAttribute("data-renderer", "calm");
  expect(stage).toHaveAttribute("data-duration", "400");
  expect(stage.className).toContain("tls-forge--calm");
});

test("artBox: der Ring der Grafik liegt auf dem Foto - Mitte der Grafik um den gemessenen Versatz verschoben", () => {
  const cfg = levelFrameConfig(42);
  const box = artBox(cfg, 200);
  const photoCx = (cfg.fit.left + cfg.fit.photo / 2) * 200;
  const ringX = box.left + cfg.ring.cx * box.size;
  expect(ringX).toBeCloseTo(photoCx, 6);
  expect(box.size).toBeCloseTo(cfg.fit.photo * cfg.scale * 200, 6);
});
