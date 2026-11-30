import { act, renderHook } from "@testing-library/react";
import { CHAT_FULLSCREEN_ATTR, CHAT_FULLSCREEN_QUERY, applyViewport, useChatFullscreen } from "./useChatFullscreen";

// Chat am Handy als Vollbild (#1243): unter 768 px gilt das Vollbild, <html> trägt die Marke (Kopf, Fußzeile und Leiste
// fallen weg), und die Unterhaltung ist so hoch wie der sichtbare Ausschnitt - mit offener Tastatur entsprechend kleiner.

function fakeWindow({ small = true, height = 844, offsetTop = 0 } = {}) {
  const query = new globalThis.EventTarget();
  query.matches = small;
  query.media = CHAT_FULLSCREEN_QUERY;
  const viewport = new globalThis.EventTarget();
  viewport.height = height;
  viewport.offsetTop = offsetTop;
  return {
    document,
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

afterEach(() => {
  document.documentElement.removeAttribute(CHAT_FULLSCREEN_ATTR);
});

test("am Handy mit offener Unterhaltung: Marke an <html>, Höhe aus dem sichtbaren Ausschnitt", () => {
  const win = fakeWindow({ height: 844 });
  const ref = shell();
  const { result } = renderHook(() => useChatFullscreen(true, ref, win));
  expect(result.current).toBe(true);
  expect(win.matchMedia).toHaveBeenCalledWith(CHAT_FULLSCREEN_QUERY);
  expect(document.documentElement.getAttribute(CHAT_FULLSCREEN_ATTR)).toBe("1");
  expect(ref.current.style.getPropertyValue("--tls-chat-vh")).toBe("844px");
  expect(ref.current.style.getPropertyValue("--tls-chat-top")).toBe("0px");
});

test("die Tastatur geht auf: die Unterhaltung wird niedriger und rückt mit dem Ausschnitt mit", () => {
  const win = fakeWindow({ height: 844 });
  const ref = shell();
  renderHook(() => useChatFullscreen(true, ref, win));
  act(() => {
    win.viewport.height = 508.4;
    win.viewport.offsetTop = 120;
    win.viewport.dispatchEvent(new Event("resize"));
  });
  expect(ref.current.style.getPropertyValue("--tls-chat-vh")).toBe("508px");
  expect(ref.current.style.getPropertyValue("--tls-chat-top")).toBe("120px");
  act(() => {
    win.viewport.offsetTop = 0;
    win.viewport.dispatchEvent(new Event("scroll"));
  });
  expect(ref.current.style.getPropertyValue("--tls-chat-top")).toBe("0px");
});

test("am PC und ohne offene Unterhaltung kein Vollbild", () => {
  const pc = fakeWindow({ small: false });
  const { result } = renderHook(() => useChatFullscreen(true, shell(), pc));
  expect(result.current).toBe(false);
  expect(document.documentElement.hasAttribute(CHAT_FULLSCREEN_ATTR)).toBe(false);

  const phone = fakeWindow();
  const list = renderHook(() => useChatFullscreen(false, shell(), phone));
  expect(list.result.current).toBe(false);
  expect(document.documentElement.hasAttribute(CHAT_FULLSCREEN_ATTR)).toBe(false);
});

test("Zurück zur Liste oder Drehen ins Breitformat: Marke und Werte gehen weg", () => {
  const win = fakeWindow();
  const ref = shell();
  const { result, rerender } = renderHook(({ active }) => useChatFullscreen(active, ref, win), { initialProps: { active: true } });
  expect(document.documentElement.hasAttribute(CHAT_FULLSCREEN_ATTR)).toBe(true);

  act(() => {
    win.query.matches = false;
    win.query.dispatchEvent(new Event("change"));
  });
  expect(result.current).toBe(false);
  expect(document.documentElement.hasAttribute(CHAT_FULLSCREEN_ATTR)).toBe(false);
  expect(ref.current.style.getPropertyValue("--tls-chat-vh")).toBe("");

  act(() => {
    win.query.matches = true;
    win.query.dispatchEvent(new Event("change"));
  });
  expect(document.documentElement.hasAttribute(CHAT_FULLSCREEN_ATTR)).toBe(true);
  rerender({ active: false });
  expect(document.documentElement.hasAttribute(CHAT_FULLSCREEN_ATTR)).toBe(false);
});

test("ohne matchMedia (alte Browser) bleibt alles beim CSS", () => {
  const { result } = renderHook(() => useChatFullscreen(true, shell(), { document }));
  expect(result.current).toBe(false);
  expect(document.documentElement.hasAttribute(CHAT_FULLSCREEN_ATTR)).toBe(false);
});

test("applyViewport rundet und ignoriert fehlende Werte", () => {
  const element = document.createElement("div");
  applyViewport(element, { height: 0, offsetTop: -3 });
  expect(element.style.getPropertyValue("--tls-chat-vh")).toBe("");
  expect(element.style.getPropertyValue("--tls-chat-top")).toBe("0px");
  applyViewport(null, { height: 10 });
  applyViewport(element, null);
});
