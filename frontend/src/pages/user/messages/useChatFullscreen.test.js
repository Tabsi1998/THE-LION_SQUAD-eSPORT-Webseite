import { StrictMode, createElement } from "react";
import { act, renderHook } from "@testing-library/react";
import { CHAT_FULLSCREEN_ATTR, CHAT_FULLSCREEN_QUERY, applyViewport, holdFullscreenMark, useChatFullscreen } from "./useChatFullscreen";

// Chat am Handy als Vollbild (#1243): unter 768 px gilt das Vollbild, <html> trägt die Marke (Kopf, Fußzeile und Leiste
// fallen weg), und die Unterhaltung ist so groß wie der sichtbare Ausschnitt - mit offener Tastatur entsprechend kleiner.
// Die Marke räumt der Hook selbst weg (Unmount in der Testbibliothek); kein Test entfernt sie von Hand.

function fakeWindow({ small = true, height = 844, width = 390, offsetTop = 0, offsetLeft = 0, scale = 1, innerHeight = 844 } = {}) {
  const query = new globalThis.EventTarget();
  query.matches = small;
  query.media = CHAT_FULLSCREEN_QUERY;
  const viewport = new globalThis.EventTarget();
  Object.assign(viewport, { height, width, offsetTop, offsetLeft, scale });
  return {
    document,
    innerHeight,
    visualViewport: viewport,
    matchMedia: vi.fn(() => query),
    requestAnimationFrame: (callback) => {
      callback();
      return 0;
    },
    cancelAnimationFrame: () => {},
    query,
    viewport,
  };
}

function shell() {
  return { current: document.createElement("section") };
}

const marked = () => document.documentElement.getAttribute(CHAT_FULLSCREEN_ATTR) === "1";
const vars = (element) => ["--tls-chat-vh", "--tls-chat-vw", "--tls-chat-top", "--tls-chat-left"].map((name) => element.style.getPropertyValue(name));

afterEach(() => {
  // Jeder Test hängt seine Hooks über die Testbibliothek wieder aus - danach darf keine Marke übrig sein.
  expect(document.documentElement.hasAttribute(CHAT_FULLSCREEN_ATTR)).toBe(false);
});

test("am Handy mit offener Unterhaltung: Marke an <html>, Größe aus dem sichtbaren Ausschnitt", () => {
  const win = fakeWindow({ height: 844, width: 390 });
  const ref = shell();
  const { result, unmount } = renderHook(() => useChatFullscreen(true, ref, win));
  expect(result.current).toBe(true);
  expect(win.matchMedia).toHaveBeenCalledWith(CHAT_FULLSCREEN_QUERY);
  expect(marked()).toBe(true);
  expect(vars(ref.current)).toEqual(["844px", "390px", "0px", "0px"]);
  expect(ref.current.hasAttribute("data-keyboard")).toBe(false);
  unmount();
});

test("die Tastatur geht auf: niedriger, mit dem Ausschnitt nach unten verschoben (iOS), Tastatur markiert", () => {
  const win = fakeWindow({ height: 844 });
  const ref = shell();
  const { unmount } = renderHook(() => useChatFullscreen(true, ref, win));
  act(() => {
    win.viewport.height = 508.4;
    win.viewport.offsetTop = 120;
    win.viewport.dispatchEvent(new Event("resize"));
  });
  expect(vars(ref.current)).toEqual(["508px", "390px", "120px", "0px"]);
  expect(ref.current.getAttribute("data-keyboard")).toBe("1");
  act(() => {
    win.viewport.height = 844;
    win.viewport.offsetTop = 0;
    win.viewport.dispatchEvent(new Event("scroll"));
  });
  expect(vars(ref.current)).toEqual(["844px", "390px", "0px", "0px"]);
  expect(ref.current.hasAttribute("data-keyboard")).toBe(false);
  unmount();
});

test("herangezoomt: die Unterhaltung folgt dem Ausschnitt auch seitlich; Zoom allein ist keine Tastatur", () => {
  const win = fakeWindow({ height: 844 / 1.5, width: 390 / 1.5, offsetTop: 40, offsetLeft: 65, scale: 1.5 });
  const ref = shell();
  const { unmount } = renderHook(() => useChatFullscreen(true, ref, win));
  expect(vars(ref.current)).toEqual(["563px", "260px", "40px", "65px"]);
  expect(ref.current.hasAttribute("data-keyboard")).toBe(false);
  unmount();
});

test("unmount: Marke weg, Werte weg, ein späteres resize ändert nichts mehr (Zuhörer abgemeldet)", () => {
  const win = fakeWindow();
  const ref = shell();
  const removed = vi.spyOn(win.viewport, "removeEventListener");
  const { unmount } = renderHook(() => useChatFullscreen(true, ref, win));
  expect(marked()).toBe(true);
  unmount();
  expect(marked()).toBe(false);
  expect(vars(ref.current)).toEqual(["", "", "", ""]);
  expect(removed).toHaveBeenCalledWith("resize", expect.any(Function));
  expect(removed).toHaveBeenCalledWith("scroll", expect.any(Function));
  win.viewport.height = 400;
  win.viewport.dispatchEvent(new Event("resize"));
  win.viewport.dispatchEvent(new Event("scroll"));
  expect(ref.current.getAttribute("style") || "").toBe("");
});

test("zwei Halter (zweite Instanz): die Marke bleibt, bis der letzte loslässt", () => {
  const first = renderHook(() => useChatFullscreen(true, shell(), fakeWindow()));
  const second = renderHook(() => useChatFullscreen(true, shell(), fakeWindow()));
  expect(marked()).toBe(true);
  first.unmount();
  expect(marked()).toBe(true);
  second.unmount();
  expect(marked()).toBe(false);
});

test("StrictMode hängt doppelt ein und wieder aus - die Marke steht danach und geht beim Aushängen weg", () => {
  const ref = shell();
  const win = fakeWindow();
  const { unmount } = renderHook(() => useChatFullscreen(true, ref, win), { wrapper: ({ children }) => createElement(StrictMode, null, children) });
  expect(marked()).toBe(true);
  expect(vars(ref.current)[0]).toBe("844px");
  unmount();
  expect(marked()).toBe(false);
});

test("holdFullscreenMark: doppeltes Lösen desselben Halts zählt nur einmal", () => {
  const a = holdFullscreenMark(document);
  const b = holdFullscreenMark(document);
  a();
  a();
  expect(marked()).toBe(true);
  b();
  expect(marked()).toBe(false);
});

test("am PC und ohne offene Unterhaltung kein Vollbild", () => {
  const pc = renderHook(() => useChatFullscreen(true, shell(), fakeWindow({ small: false })));
  expect(pc.result.current).toBe(false);
  expect(marked()).toBe(false);
  pc.unmount();

  const list = renderHook(() => useChatFullscreen(false, shell(), fakeWindow()));
  expect(list.result.current).toBe(false);
  expect(marked()).toBe(false);
  list.unmount();
});

test("Zurück zur Liste oder Drehen ins Breitformat: Marke und Werte gehen weg", () => {
  const win = fakeWindow();
  const ref = shell();
  const { result, rerender, unmount } = renderHook(({ active }) => useChatFullscreen(active, ref, win), { initialProps: { active: true } });
  expect(marked()).toBe(true);

  act(() => {
    win.query.matches = false;
    win.query.dispatchEvent(new Event("change"));
  });
  expect(result.current).toBe(false);
  expect(marked()).toBe(false);
  expect(vars(ref.current)[0]).toBe("");

  act(() => {
    win.query.matches = true;
    win.query.dispatchEvent(new Event("change"));
  });
  expect(marked()).toBe(true);
  rerender({ active: false });
  expect(marked()).toBe(false);
  unmount();
});

test("ohne matchMedia (alte Browser) bleibt alles beim CSS", () => {
  const { result, unmount } = renderHook(() => useChatFullscreen(true, shell(), { document }));
  expect(result.current).toBe(false);
  expect(marked()).toBe(false);
  unmount();
});

test("applyViewport rundet und ignoriert fehlende Werte", () => {
  const element = document.createElement("div");
  applyViewport(element, { height: 0, offsetTop: -3 });
  expect(vars(element)).toEqual(["", "", "0px", "0px"]);
  applyViewport(null, { height: 10 });
  applyViewport(element, null);
});
