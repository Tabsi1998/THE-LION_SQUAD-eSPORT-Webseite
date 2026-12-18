import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// jsdom kennt kein element.animate(), viele Tests setzen dafür einen Ersatz an Element.prototype. framer-motion 15 prüft
// bei jeder Animation, ob Element.prototype ein eigenes `animate` hat, und nimmt dann WAAPI (`new Animation()`,
// `cancel()`) - das fehlt in jsdom, die Tests brächen mit unbehandelten Fehlern ab (#2417). Ein Accessor eine Stufe höher
// (Node.prototype) fängt solche Zuweisungen ab: Elemente sehen den Ersatz wie bisher, Element.prototype bekommt keine
// eigene Eigenschaft, framer-motion bleibt bei seinen JS-Animationen. Nach jedem Test ist der Ersatz wieder weg.
// Tests ohne DOM (`@vitest-environment node`) haben kein `window` und brauchen das nicht.
const animateStubs = new Map();
if (typeof window !== "undefined") Object.defineProperty(window.Node.prototype, "animate", {
  configurable: true,
  get() {
    for (let target = this; target; target = Object.getPrototypeOf(target)) {
      if (animateStubs.has(target)) return animateStubs.get(target);
    }
    return undefined;
  },
  set(value) {
    animateStubs.set(this, value);
  },
});

afterEach(() => {
  cleanup();
  animateStubs.clear();
});
