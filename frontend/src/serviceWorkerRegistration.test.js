import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { announceWaiting, swNote, watchVersion } from "./serviceWorkerRegistration";

// Hinweise des Service Workers (#1908): ohne Schalter bleibt die Konsole still, mit „tls_sw_debug“ = „true“ nicht.
let info;
beforeEach(() => {
  info = vi.spyOn(console, "info").mockImplementation(() => {});
});
afterEach(() => {
  info.mockRestore();
  window.localStorage.removeItem("tls_sw_debug");
});

test("ohne Schalter schreibt der Service Worker nichts in die Konsole", () => {
  swNote("Cache aktiv");
  expect(info).not.toHaveBeenCalled();
});

test("mit Schalter steht der Hinweis in der Konsole", () => {
  window.localStorage.setItem("tls_sw_debug", "true");
  swNote("Cache aktiv");
  expect(info).toHaveBeenCalledWith("[TLS PWA] Cache aktiv");
});

test("ist der Speicher gesperrt, bleibt es still", () => {
  const getItem = vi.spyOn(window.Storage.prototype, "getItem").mockImplementation(() => {
    throw new Error("gesperrt");
  });
  swNote("Cache aktiv");
  expect(info).not.toHaveBeenCalled();
  getItem.mockRestore();
});

// Neue Website-Version ohne Klick (#3024).

test("wartender Worker zur Version, mit der die Seite schon läuft: übernimmt still, ohne Update-Meldung", async () => {
  const waiting = { postMessage: vi.fn() };
  const onUpdate = vi.fn();
  await announceWaiting({ waiting }, "a".repeat(20), { onUpdate }, { read: () => Promise.resolve("a".repeat(20)) });
  expect(waiting.postMessage).toHaveBeenCalledWith({ type: "SKIP_WAITING" });
  expect(onUpdate).not.toHaveBeenCalled();
});

test("wartender Worker und der Server hat eine neuere Version als die Seite: Update-Meldung", async () => {
  const waiting = { postMessage: vi.fn() };
  const onUpdate = vi.fn();
  const registration = { waiting };
  await announceWaiting(registration, "a".repeat(20), { onUpdate }, { read: () => Promise.resolve("b".repeat(20)) });
  expect(waiting.postMessage).not.toHaveBeenCalled();
  expect(onUpdate).toHaveBeenCalledWith(registration);
});

test("ohne bekannte Version der Seite gilt ein wartender Worker als neue Version", async () => {
  const onUpdate = vi.fn();
  await announceWaiting({ waiting: { postMessage: vi.fn() } }, null, { onUpdate });
  expect(onUpdate).toHaveBeenCalledTimes(1);
});

test("ohne Service Worker meldet der Vergleich von version.json eine neue Version genau einmal", async () => {
  const versions = ["a".repeat(20), "a".repeat(20), "b".repeat(20), "c".repeat(20)];
  const onChange = vi.fn();
  const compare = watchVersion(onChange, { read: () => Promise.resolve(versions.shift()) });
  await Promise.resolve();
  compare();
  await Promise.resolve();
  expect(onChange).not.toHaveBeenCalled();
  compare();
  await Promise.resolve();
  expect(onChange).toHaveBeenCalledTimes(1);
  compare();
  await Promise.resolve();
  expect(onChange).toHaveBeenCalledTimes(1);
});
