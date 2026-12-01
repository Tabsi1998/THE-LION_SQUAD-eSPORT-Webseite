import { render } from "@testing-library/react";
import { BreakableName } from "./BreakableName";
import { breakParts, NAME_BREAKS } from "@/lib/breakableName";
import { nameWrapClass } from "@/lib/headName";

// Umbruchstellen in Namen (#1314, Review Stufe 2): nach `_`, `.`, `-` und `@` darf eine Zeile umbrechen - als <wbr>,
// ohne unsichtbares Zeichen im Text.

test("Teile nach _ . - @ - zusammen genau der Name, Kürzel bleiben beisammen", () => {
  expect(NAME_BREAKS).toEqual(["_", ".", "-", "@"]);
  expect(breakParts("xX_Nebelwolf_Xx.Rudel")).toEqual(["xX_", "Nebelwolf_", "Xx.", "Rudel"]);
  expect(breakParts("@aleksandra_wisniewska_kowalczyk")).toEqual(["@aleksandra_", "wisniewska_", "kowalczyk"]);
  expect(breakParts("Wiśniewska-Kowalczyk")).toEqual(["Wiśniewska-", "Kowalczyk"]);
  expect(breakParts("leo@lionsquad.at")).toEqual(["leo@", "lionsquad.", "at"]);
  // Nicht am Anfang, nicht am Ende, nicht vor einem Leerzeichen, nicht nach weniger als zwei Zeichen.
  expect(breakParts("@a")).toEqual(["@a"]);
  expect(breakParts("Lions e.V.")).toEqual(["Lions e.V."]);
  expect(breakParts("Super Smash Bros. Ultimate")).toEqual(["Super Smash Bros. Ultimate"]);
  expect(breakParts("")).toEqual([""]);
  expect(breakParts(null)).toEqual([""]);
  for (const name of ["xX_Nebelwolf_Xx.Rudel", "@aleksandra_wisniewska_kowalczyk", "Leo"]) expect(breakParts(name).join("")).toBe(name);
});

test("BreakableName setzt <wbr> zwischen die Teile - der Text bleibt genau der Name (kein Zero-Width-Space)", () => {
  const { container } = render(<span data-testid="name"><BreakableName>{"xX_Nebelwolf_Xx.Rudel"}</BreakableName></span>);
  const span = container.querySelector("[data-testid='name']");
  expect(span.querySelectorAll("wbr")).toHaveLength(3);
  expect(span.textContent).toBe("xX_Nebelwolf_Xx.Rudel");
  expect(span.textContent).not.toMatch(/[\u200B\u00AD]/);
  const { container: plain } = render(<span><BreakableName>Leo</BreakableName></span>);
  expect(plain.querySelectorAll("wbr")).toHaveLength(0);
});

test("nameWrapClass zählt die Teile nach _ . @ - ein Spielername mit kurzen Teilen trennt keine Silben", () => {
  expect(nameWrapClass("xX_Nebelwolf_Xx.Rudel")).toBe("tls-wrap tls-wrap--name");
  expect(nameWrapClass("@aleksandra_wisniewska_kowalczyk")).toBe("tls-wrap tls-wrap--name");
  expect(nameWrapClass("Weltmeisterschaftsqualifikant")).toBe("tls-wrap");
});
