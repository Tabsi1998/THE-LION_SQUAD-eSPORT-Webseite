import { useEffect, useLayoutEffect, useState } from "react";

// Chat am Handy als Vollbild (#1243): Unter 768 px füllt eine offene Unterhaltung den Bildschirm. Kopfleiste, Banner,
// Fußzeile und die untere Leiste tragen `data-chat-chrome` und fallen weg, solange <html> `data-chat-fullscreen` trägt
// (index.css). Die Seite dahinter scrollt nicht mit.
//
// Größe und Lage kommen aus dem sichtbaren Ausschnitt (visualViewport): Öffnet sich die Tastatur, wird er kleiner - und
// mit ihm die Unterhaltung, damit das Eingabefeld direkt über der Tastatur sitzt. iOS schiebt dabei den Ausschnitt nach
// unten (offsetTop), beim Heranzoomen auch seitlich (offsetLeft); um so viel rückt die Unterhaltung mit. Ohne
// visualViewport bleibt es bei 100dvh aus dem CSS. Die Werte stehen als Variablen nur am Element selbst, nicht an
// <html> - so rechnet der Browser nur dessen Inhalt neu.
//
// Die Marke an <html> zählt mit: Zwei Halter (StrictMode, ein zweiter Chat) setzen sie je einmal, und erst wenn der
// letzte loslässt, geht sie weg. Gesetzt wird sie vor dem ersten Zeichnen (useLayoutEffect) - sonst blitzen Kopf und
// Leiste beim Öffnen kurz auf.

export const CHAT_FULLSCREEN_QUERY = "(max-width: 767.98px)";
export const CHAT_FULLSCREEN_ATTR = "data-chat-fullscreen";
// Ab so viel fehlender Höhe gilt die Tastatur als offen (eine Adressleiste allein ist kleiner).
export const KEYBOARD_MIN_PX = 120;

const holders = new WeakMap();

/** Setzt die Marke an <html> und gibt eine Funktion zurück, die genau diesen einen Halt wieder löst. */
export function holdFullscreenMark(doc) {
  const root = doc?.documentElement;
  if (!root) return () => {};
  holders.set(doc, (holders.get(doc) || 0) + 1);
  root.setAttribute(CHAT_FULLSCREEN_ATTR, "1");
  let released = false;
  return () => {
    if (released) return;
    released = true;
    const left = Math.max(0, (holders.get(doc) || 1) - 1);
    holders.set(doc, left);
    if (left === 0) root.removeAttribute(CHAT_FULLSCREEN_ATTR);
  };
}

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

const px = (value) => Math.max(0, Math.round(Number(value) || 0));

/**
 * Schreibt Größe und Lage des sichtbaren Ausschnitts an das Element (in px) und markiert eine offene Tastatur
 * (`data-keyboard`): Dann sitzt das Eingabefeld auf der Tastatur, und ein unterer Sicherheitsrand fiele als Lücke auf.
 */
export function applyViewport(element, viewport, layoutHeight = 0) {
  if (!element || !viewport) return;
  const height = px(viewport.height);
  const width = px(viewport.width);
  if (height) element.style.setProperty("--tls-chat-vh", `${height}px`);
  if (width) element.style.setProperty("--tls-chat-vw", `${width}px`);
  element.style.setProperty("--tls-chat-top", `${px(viewport.offsetTop)}px`);
  element.style.setProperty("--tls-chat-left", `${px(viewport.offsetLeft)}px`);
  const visible = (Number(viewport.height) || 0) * (Number(viewport.scale) || 1);
  const keyboard = Boolean(layoutHeight && visible && layoutHeight - visible >= KEYBOARD_MIN_PX);
  if (keyboard) element.setAttribute("data-keyboard", "1");
  else element.removeAttribute("data-keyboard");
}

const VIEWPORT_VARS = ["--tls-chat-vh", "--tls-chat-vw", "--tls-chat-top", "--tls-chat-left"];

/**
 * Vollbild für die offene Unterhaltung: `active` heißt „eine Unterhaltung ist offen“, `shellRef` zeigt auf ihren Rahmen.
 * Gibt zurück, ob das Vollbild gerade gilt.
 */
export function useChatFullscreen(active, shellRef, win = typeof window === "undefined" ? null : window) {
  const small = useSmallScreen(win);
  const fullscreen = Boolean(active && small);

  useLayoutEffect(() => {
    if (!fullscreen || !win?.document) return undefined;
    const release = holdFullscreenMark(win.document);
    const element = shellRef?.current;
    const viewport = win.visualViewport;
    let frame = 0;
    const update = () => {
      frame = 0;
      applyViewport(element, viewport, win.innerHeight);
    };
    const schedule = () => {
      if (frame) return;
      frame = typeof win.requestAnimationFrame === "function" ? win.requestAnimationFrame(update) : (update(), 0);
    };
    update();
    viewport?.addEventListener?.("resize", schedule);
    viewport?.addEventListener?.("scroll", schedule);
    return () => {
      release();
      viewport?.removeEventListener?.("resize", schedule);
      viewport?.removeEventListener?.("scroll", schedule);
      if (frame && typeof win.cancelAnimationFrame === "function") win.cancelAnimationFrame(frame);
      VIEWPORT_VARS.forEach((name) => element?.style.removeProperty(name));
      element?.removeAttribute("data-keyboard");
    };
  }, [fullscreen, shellRef, win]);

  return fullscreen;
}
