import { act, render } from "@testing-library/react";

// Sichtbarkeit (#1955): ein Logo zählt einmal je Seitenaufruf, erst ab halb im Bild, gemeldet gesammelt - nur Kennungen.
const keepaliveRequest = vi.fn(async () => null);
vi.mock("./api", () => ({ keepaliveRequest }));
const { createImpressionLog, useSponsorImpressions } = await import("./sponsorImpressions");

let observers = [];
class FakeObserver {
  constructor(callback, options) {
    this.callback = callback;
    this.options = options;
    this.nodes = new Set();
    observers.push(this);
  }
  observe(node) { this.nodes.add(node); }
  unobserve(node) { this.nodes.delete(node); }
  disconnect() { this.nodes.clear(); }
  fire(node, ratio) { this.callback([{ target: node, isIntersecting: ratio > 0, intersectionRatio: ratio }]); }
}

function Logos({ ids, source = "sponsors-page" }) {
  const track = useSponsorImpressions(source);
  return ids.map((id) => <span key={id} data-testid={`logo-${id}`} ref={track(id)} />);
}

beforeEach(() => {
  observers = [];
  keepaliveRequest.mockClear();
  vi.stubGlobal("IntersectionObserver", FakeObserver);
  vi.useFakeTimers();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

test("createImpressionLog: jede Kennung einmal", () => {
  const log = createImpressionLog();
  expect([log.seen("a"), log.seen("a"), log.seen("b"), log.seen("")]).toEqual([true, false, true, false]);
  expect(log.drain()).toEqual(["a", "b"]);
  expect(log.drain()).toEqual([]);
  expect(log.seen("a")).toBe(false);
});

test("erst ab halb im Bild, einmal je Seitenaufruf, gesammelt gemeldet", async () => {
  const { getByTestId, unmount } = render(<Logos ids={["s1", "s2", "s3"]} />);
  const [observer] = observers;
  expect(observer.options.threshold).toBe(0.5);
  await act(async () => {
    observer.fire(getByTestId("logo-s1"), 0.3);   // knapp angeschnitten: zählt nicht
    observer.fire(getByTestId("logo-s2"), 0.8);
    observer.fire(getByTestId("logo-s2"), 1);     // dasselbe Logo noch einmal: zählt nicht doppelt
    observer.fire(getByTestId("logo-s1"), 0.6);
  });
  expect(keepaliveRequest).not.toHaveBeenCalled();
  await act(async () => { vi.advanceTimersByTime(1600); });
  expect(keepaliveRequest).toHaveBeenCalledTimes(1);
  expect(keepaliveRequest).toHaveBeenCalledWith("POST", "/sponsors/sichtbar", { quelle: "sponsors-page", sponsor_ids: ["s2", "s1"] });
  // Was beim Verlassen noch offen ist, geht mit.
  await act(async () => { observer.fire(getByTestId("logo-s3"), 1); });
  unmount();
  expect(keepaliveRequest).toHaveBeenLastCalledWith("POST", "/sponsors/sichtbar", { quelle: "sponsors-page", sponsor_ids: ["s3"] });
});

test("ohne IntersectionObserver wird nichts gezählt - und nichts geschätzt", async () => {
  vi.stubGlobal("IntersectionObserver", undefined);
  const { unmount } = render(<Logos ids={["s1"]} />);
  unmount();
  expect(keepaliveRequest).not.toHaveBeenCalled();
});
