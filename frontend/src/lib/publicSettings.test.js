import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { get } = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("@/lib/api", () => ({ api: { get } }));

import { emitApiInvalidation } from "@/lib/apiInvalidation";
import { PUBLIC_SETTINGS_REUSE_MS, loadPublicSettings, resetPublicSettingsForTests } from "@/lib/publicSettings";

function deferred() {
  let resolve;
  const promise = new Promise((r) => {
    resolve = r;
  });
  return { promise, resolve };
}

describe("loadPublicSettings (#1804)", () => {
  beforeEach(() => {
    resetPublicSettingsForTests();
    get.mockReset();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("teilt gleichzeitige Aufrufe auf eine Anfrage", async () => {
    get.mockResolvedValue({ data: { site_name: "A" } });
    const results = await Promise.all([1, 2, 3, 4, 5].map(() => loadPublicSettings()));
    expect(get).toHaveBeenCalledTimes(1);
    expect(get).toHaveBeenCalledWith("/settings/public");
    results.forEach((value) => expect(value).toEqual({ site_name: "A" }));
  });

  it("nutzt eine frische Antwort kurz weiter und fragt danach neu", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    get.mockResolvedValueOnce({ data: { v: 1 } }).mockResolvedValueOnce({ data: { v: 2 } });
    expect(await loadPublicSettings()).toEqual({ v: 1 });
    expect(await loadPublicSettings()).toEqual({ v: 1 });
    expect(get).toHaveBeenCalledTimes(1);
    vi.setSystemTime(Date.now() + PUBLIC_SETTINGS_REUSE_MS + 1);
    expect(await loadPublicSettings()).toEqual({ v: 2 });
    expect(get).toHaveBeenCalledTimes(2);
  });

  it("lädt nach einer Änderung an den Einstellungen sofort neu", async () => {
    get.mockResolvedValueOnce({ data: { v: 1 } }).mockResolvedValueOnce({ data: { v: 2 } });
    expect(await loadPublicSettings()).toEqual({ v: 1 });
    emitApiInvalidation({ path: "/api/settings/branding" });
    expect(await loadPublicSettings()).toEqual({ v: 2 });
    expect(get).toHaveBeenCalledTimes(2);
  });

  it("hängt sich nach einer Änderung nicht an eine ältere, noch laufende Anfrage", async () => {
    const old = deferred();
    get.mockReturnValueOnce(old.promise).mockResolvedValueOnce({ data: { v: 2 } });
    const first = loadPublicSettings();
    emitApiInvalidation({ path: "/api/settings/branding" });
    const second = loadPublicSettings();
    old.resolve({ data: { v: 1 } });
    expect(await first).toEqual({ v: 1 });
    expect(await second).toEqual({ v: 2 });
    // Die alte Antwort darf den neuen Stand nicht als Zwischenspeicher überschreiben.
    expect(await loadPublicSettings()).toEqual({ v: 2 });
    expect(get).toHaveBeenCalledTimes(2);
  });

  it("andere Änderungen lassen den Zwischenspeicher stehen", async () => {
    get.mockResolvedValue({ data: { v: 1 } });
    await loadPublicSettings();
    emitApiInvalidation({ path: "/api/tournaments/abc" });
    await loadPublicSettings();
    expect(get).toHaveBeenCalledTimes(1);
  });

  it("ein Fehlschlag wird nicht gemerkt", async () => {
    get.mockRejectedValueOnce(new Error("offline")).mockResolvedValueOnce({ data: { v: 1 } });
    await expect(loadPublicSettings()).rejects.toThrow("offline");
    expect(await loadPublicSettings()).toEqual({ v: 1 });
    expect(get).toHaveBeenCalledTimes(2);
  });
});
