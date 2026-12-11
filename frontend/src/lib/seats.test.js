import { describe, expect, it } from "vitest";

import { shownSeats } from "./seats";

describe("shownSeats (#2904)", () => {
  it("deckelt überbuchte Turniere auf die Höchstzahl", () => {
    expect(shownSeats(33, 32)).toBe(32);
    expect(shownSeats(32, 32)).toBe(32);
    expect(shownSeats(12, 32)).toBe(12);
  });

  it("lässt die Zahl ohne Höchstzahl stehen und kommt mit leeren Werten zurecht", () => {
    expect(shownSeats(40, null)).toBe(40);
    expect(shownSeats(40, 0)).toBe(40);
    expect(shownSeats(undefined, 32)).toBe(0);
    expect(shownSeats(-1, 32)).toBe(0);
  });
});
