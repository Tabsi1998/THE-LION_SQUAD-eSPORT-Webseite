import { afterEach, describe, expect, it, vi } from "vitest";
import { deviceNow, steadyNow } from "./clock";

describe("clock", () => {
  afterEach(() => vi.restoreAllMocks());

  it("liest die Geräteuhr bei jedem Aufruf neu", () => {
    const now = vi.spyOn(Date, "now").mockReturnValueOnce(1000).mockReturnValueOnce(2500);
    expect(deviceNow()).toBe(1000);
    expect(deviceNow()).toBe(2500);
    expect(now).toHaveBeenCalledTimes(2);
  });

  it("liest die stetige Uhr bei jedem Aufruf neu", () => {
    vi.spyOn(performance, "now").mockReturnValueOnce(12.5).mockReturnValueOnce(40);
    expect(steadyNow()).toBe(12.5);
    expect(steadyNow()).toBe(40);
  });
});
