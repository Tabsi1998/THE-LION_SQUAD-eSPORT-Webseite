import { act, render } from "@testing-library/react";
import { useVisibleRefresh } from "./useVisibleRefresh";

// Bestand der Getränke-Strichliste (#2655): Verwaltung, Kasse, Terminal und Handy laden im Takt nach - aber nur, solange
// die Seite sichtbar ist. Ein versteckter Tab fragt nie.

function View({ load, ms = 30000, enabled = true }) {
  useVisibleRefresh(load, ms, { enabled });
  return null;
}

let visibility = "visible";

function setVisibility(state) {
  visibility = state;
  act(() => {
    document.dispatchEvent(new Event("visibilitychange"));
  });
}

beforeEach(() => {
  visibility = "visible";
  vi.spyOn(document, "visibilityState", "get").mockImplementation(() => visibility);
  vi.useFakeTimers({ toFake: ["setInterval", "clearInterval", "setTimeout", "clearTimeout", "Date"] });
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

test("lädt im Takt nach, solange die Seite sichtbar ist", () => {
  const load = vi.fn();
  render(<View load={load} />);
  act(() => { vi.advanceTimersByTime(30000); });
  expect(load).toHaveBeenCalledTimes(1);
  act(() => { vi.advanceTimersByTime(60000); });
  expect(load).toHaveBeenCalledTimes(3);
});

test("in einem versteckten Tab lädt sie nie nach", () => {
  const load = vi.fn();
  render(<View load={load} />);
  setVisibility("hidden");
  act(() => { vi.advanceTimersByTime(5 * 60000); });
  expect(load).not.toHaveBeenCalled();
});

test("wieder sichtbar und älter als der Takt: sofort nachladen, sonst nicht", () => {
  const load = vi.fn();
  render(<View load={load} />);
  setVisibility("hidden");
  act(() => { vi.advanceTimersByTime(10000); });
  setVisibility("visible");
  expect(load).not.toHaveBeenCalled();
  setVisibility("hidden");
  act(() => { vi.advanceTimersByTime(40000); });
  expect(load).not.toHaveBeenCalled();
  setVisibility("visible");
  expect(load).toHaveBeenCalledTimes(1);
});

test("abgeschaltet oder nach dem Verlassen der Seite kein Takt mehr", () => {
  const load = vi.fn();
  const { rerender, unmount } = render(<View load={load} enabled={false} />);
  act(() => { vi.advanceTimersByTime(90000); });
  expect(load).not.toHaveBeenCalled();
  rerender(<View load={load} enabled />);
  act(() => { vi.advanceTimersByTime(30000); });
  expect(load).toHaveBeenCalledTimes(1);
  unmount();
  act(() => { vi.advanceTimersByTime(90000); });
  setVisibility("visible");
  expect(load).toHaveBeenCalledTimes(1);
});

test("läuft eine Abfrage noch, fällt der nächste Takt aus", async () => {
  let finish;
  const load = vi.fn(() => new Promise((resolve) => { finish = resolve; }));
  render(<View load={load} />);
  act(() => { vi.advanceTimersByTime(60000); });
  expect(load).toHaveBeenCalledTimes(1);
  await act(async () => { finish(); });
  act(() => { vi.advanceTimersByTime(30000); });
  expect(load).toHaveBeenCalledTimes(2);
});
