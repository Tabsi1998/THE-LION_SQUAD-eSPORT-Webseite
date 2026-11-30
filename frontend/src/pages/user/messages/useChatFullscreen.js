import { useEffect, useState } from "react";

// Chat am Handy als Vollbild (#1243): Unter 768 px füllt eine offene Unterhaltung den Bildschirm. Kopfleiste, Banner,
// Fußzeile und die untere Leiste tragen `data-chat-chrome` und fallen weg, solange <html> `data-chat-fullscreen` trägt
// (index.css). Die Seite dahinter scrollt nicht mit.
//
// Die Höhe kommt aus dem sichtbaren Ausschnitt (visualViewport): Öffnet sich die Tastatur, wird er kleiner - und mit
// ihm die Unterhaltung, damit das Eingabefeld direkt über der Tastatur sitzt. iOS schiebt dabei den Ausschnitt nach
// unten (offsetTop); um so viel rückt die Unterhaltung mit. Ohne visualViewport bleibt es bei 100dvh aus dem CSS.
// Die Werte stehen als Variablen nur am Element selbst, nicht an <html> - so rechnet der Browser nur dessen Inhalt neu.

export const CHAT_FULLSCREEN_QUERY = "(max-width: 767.98px)";
export const CHAT_FULLSCREEN_ATTR = "data-chat-fullscreen";

function mediaQuery(win) {
  if (!win || typeof win.matchMedia !== "function") return null;
  try {
    return win.matchMedia(CHAT_FULLSCREEN_QUERY);
  } catch {
    return null;
  }
}

/** Passt die Unterhaltung gerade als Vollbild? Nur am Handy-Format; ohne Auskunft des Browsers nein. */
export function useSmallScreen(win = typeof window === "undefined" ? null : window) {
  const [small, setSmall] = useState(() => Boolean(mediaQuery(win)?.matches));
  useEffect(() => {
    const query = mediaQuery(win);
    if (!query) return undefined;
    const update = () => setSmall(query.matches);
    update();
    query.addEventListener?.("change", update);
    return () => query.removeEventListener?.("change", update);
  }, [win]);
  return small;
}

/** Schreibt Höhe und Versatz des sichtbaren Ausschnitts an das Element (in px). */
export function applyViewport(element, viewport) {
  if (!element || !viewport) return;
  const height = Math.max(0, Math.round(Number(viewport.height) || 0));
  const top = Math.max(0, Math.round(Number(viewport.offsetTop) || 0));
  if (height) element.style.setProperty("--tls-chat-vh", `${height}px`);
  element.style.setProperty("--tls-chat-top", `${top}px`);
}

/**
 * Vollbild für die offene Unterhaltung: `active` heißt „eine Unterhaltung ist offen“, `shellRef` zeigt auf ihren Rahmen.
 * Gibt zurück, ob das Vollbild gerade gilt.
 */
export function useChatFullscreen(active, shellRef, win = typeof window === "undefined" ? null : window) {
  const small = useSmallScreen(win);
  const fullscreen = Boolean(active && small);

  useEffect(() => {
    if (!fullscreen || !win?.document) return undefined;
    const root = win.document.documentElement;
    const element = shellRef?.current;
    root.setAttribute(CHAT_FULLSCREEN_ATTR, "1");
    const viewport = win.visualViewport;
    let frame = 0;
    const update = () => {
      frame = 0;
      applyViewport(element, viewport);
    };
    const schedule = () => {
      if (frame) return;
      frame = typeof win.requestAnimationFrame === "function" ? win.requestAnimationFrame(update) : (update(), 0);
    };
    update();
    viewport?.addEventListener?.("resize", schedule);
    viewport?.addEventListener?.("scroll", schedule);
    return () => {
      root.removeAttribute(CHAT_FULLSCREEN_ATTR);
      viewport?.removeEventListener?.("resize", schedule);
      viewport?.removeEventListener?.("scroll", schedule);
      if (frame && typeof win.cancelAnimationFrame === "function") win.cancelAnimationFrame(frame);
      element?.style.removeProperty("--tls-chat-vh");
      element?.style.removeProperty("--tls-chat-top");
    };
  }, [fullscreen, shellRef, win]);

  return fullscreen;
}
