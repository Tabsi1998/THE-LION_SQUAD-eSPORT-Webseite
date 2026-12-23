import { backLink, clickTarget, isBackward, MORPH_NAME, morphKey, morphSource, navigateWithTransition, quietPath, routeCommitted, routeKey, takeTransitionShown, transitionPending, transitionsAvailable, waitForRoute } from "./viewTransition";

// Seitenwechsel (#1073): welcher Klick einen Übergang bekommt, wie lange der Browser auf die neue Seite wartet, und
// dass ohne Übergangs-Funktion einfach navigiert wird.

const win = { location: new URL("https://lionsquad.test/news?seite=2") };

function click(href, { attrs = {}, ...init } = {}) {
  const anchor = document.createElement("a");
  anchor.setAttribute("href", href);
  for (const [key, value] of Object.entries(attrs)) anchor.setAttribute(key, value);
  const inner = document.createElement("span");
  anchor.appendChild(inner);
  // Absolut machen wie im Browser auf lionsquad.test.
  Object.defineProperty(anchor, "href", { value: new URL(href, win.location.href).href });
  return { target: inner, button: 0, defaultPrevented: false, metaKey: false, ctrlKey: false, shiftKey: false, altKey: false, ...init };
}

test("clickTarget: nur ein einfacher Klick auf eine andere Seite dieser Website", () => {
  expect(clickTarget(click("/teams"), win)).toBe("/teams");
  expect(clickTarget(click("/news?seite=3"), win)).toBe("/news?seite=3");
  // Neuer Tab, Download, andere Website, Sprungmarke, gleiche Seite, eigene Taste, ausdrücklich ohne.
  expect(clickTarget(click("/teams", { ctrlKey: true }), win)).toBeNull();
  expect(clickTarget(click("/teams", { button: 1 }), win)).toBeNull();
  expect(clickTarget(click("/teams", { attrs: { target: "_blank" } }), win)).toBeNull();
  expect(clickTarget(click("/teams", { attrs: { download: "" } }), win)).toBeNull();
  expect(clickTarget(click("/teams", { attrs: { "data-route-plain": "" } }), win)).toBeNull();
  expect(clickTarget(click("https://example.org/teams"), win)).toBeNull();
  expect(clickTarget(click("/teams#kader"), win)).toBeNull();
  expect(clickTarget(click("/news?seite=2"), win)).toBeNull();
  expect(clickTarget(click("/teams", { defaultPrevented: true }), win)).toBeNull();
  // Nicht in den Admin, nicht auf TV und Einrichtung - und nicht aus dem Admin heraus.
  expect(clickTarget(click("/admin/news"), win)).toBeNull();
  expect(clickTarget(click("/display/bracket/x"), win)).toBeNull();
  expect(clickTarget(click("/news"), { location: new URL("https://lionsquad.test/admin") })).toBeNull();
  expect(quietPath("/administration")).toBe(false);
});

test("routeKey: Pfad und Suche, Sprungmarken zählen nicht", () => {
  expect(routeKey("/teams?x=1", "https://lionsquad.test/")).toBe("/teams?x=1");
  expect(routeKey({ pathname: "/teams", search: "?x=1", hash: "" })).toBe("/teams?x=1");
  expect(routeKey({ pathname: "/teams", hash: "#kader" })).toBeNull();
  expect(routeKey(null)).toBeNull();
});

test("waitForRoute: die neue Seite lässt den Übergang los, sonst nach der Wartezeit", async () => {
  vi.useFakeTimers();
  try {
    const shown = waitForRoute("/teams", 400);
    expect(transitionPending()).toBe(true);
    expect(routeCommitted("/news")).toBe(false);
    expect(routeCommitted("/teams")).toBe(true);
    await expect(shown).resolves.toBe(true);
    expect(transitionPending()).toBe(false);
    // PublicLayout fragt einmal, ob die Seite über den Übergang kam.
    expect(takeTransitionShown("/teams")).toBe(true);
    expect(takeTransitionShown("/teams")).toBe(false);

    const late = waitForRoute("/langsam", 400);
    vi.advanceTimersByTime(400);
    await expect(late).resolves.toBe(false);
    expect(transitionPending()).toBe(false);
    expect(routeCommitted("/langsam")).toBe(false);
  } finally {
    vi.useRealTimers();
  }
});

test("navigateWithTransition: im Übergang navigieren, Klasse nur solange er läuft; ohne Funktion sofort", async () => {
  let finish;
  const finished = new Promise((resolve) => { finish = resolve; });
  const calls = [];
  const fakeWin = {
    document: {
      documentElement: document.createElement("html"),
      startViewTransition(update) {
        calls.push(update());
        return { finished };
      },
    },
  };
  const go = vi.fn();
  navigateWithTransition(fakeWin, "/teams", go);
  expect(go).toHaveBeenCalledTimes(1);
  expect(fakeWin.document.documentElement.classList.contains("tls-vt")).toBe(true);
  expect(routeCommitted("/teams")).toBe(true);
  await expect(calls[0]).resolves.toBe(true);
  finish();
  await finished;
  await Promise.resolve();
  expect(fakeWin.document.documentElement.classList.contains("tls-vt")).toBe(false);

  const broken = { document: { documentElement: document.createElement("html"), startViewTransition() { throw new Error("nein"); } } };
  const plain = vi.fn();
  navigateWithTransition(broken, "/x", plain);
  expect(plain).toHaveBeenCalledTimes(1);
  expect(broken.document.documentElement.classList.contains("tls-vt")).toBe(false);
});

test("transitionsAvailable: nur mit Übergangs-Funktion und ohne „Bewegung reduzieren“", () => {
  const withMotion = { document: { startViewTransition() {} }, matchMedia: () => ({ matches: false }) };
  const reduced = { document: { startViewTransition() {} }, matchMedia: () => ({ matches: true }) };
  expect(transitionsAvailable(withMotion)).toBe(true);
  expect(transitionsAvailable(reduced)).toBe(false);
  expect(transitionsAvailable({ document: {} })).toBe(false);
  expect(transitionsAvailable(null)).toBe(false);
});

// Flüssige Seitenübergänge (#1678): geteiltes Element, Richtung, Abbrechen mitten im Übergang.

function morphWin() {
  const finishers = [];
  const updates = [];
  const skipped = [];
  const fakeWin = {
    document: {
      documentElement: document.createElement("html"),
      querySelectorAll: (selector) => document.querySelectorAll(selector),
      startViewTransition(update) {
        updates.push(update());
        let finish;
        const finished = new Promise((resolve) => { finish = resolve; });
        finishers.push(finish);
        const index = finishers.length - 1;
        return { finished, skipTransition: () => { skipped.push(index); finish(); } };
      },
    },
  };
  return { fakeWin, finishers, updates, skipped };
}

test("isBackward: der Weg nach oben läuft rückwärts, die Startseite nicht", () => {
  expect(isBackward("/tournaments/cup", "/tournaments")).toBe(true);
  expect(isBackward("/tournaments/cup/bracket", "/tournaments/cup?tab=1")).toBe(true);
  expect(isBackward("/tournaments", "/tournaments/cup")).toBe(false);
  expect(isBackward("/tournaments-alt/x", "/tournaments")).toBe(false);
  expect(isBackward("/news/x", "/")).toBe(false);
  expect(isBackward("/news", "/news")).toBe(false);
});

test("morphKey und backLink: Schlüssel am Link oder darin, Zurück ausdrücklich", () => {
  const plain = click("/teams");
  expect(morphKey(plain)).toBeNull();
  expect(backLink(plain)).toBe(false);
  const own = click("/u/leo", { attrs: { "data-vt-morph": "player-leo", "data-vt-back": "" } });
  expect(morphKey(own)).toBe("player-leo");
  expect(backLink(own)).toBe(true);
  const inner = click("/tournaments/cup");
  const media = document.createElement("div");
  media.setAttribute("data-vt-morph", "tournament-cup");
  inner.target.closest("a").appendChild(media);
  expect(morphKey(inner)).toBe("tournament-cup");
  expect(morphKey(null)).toBeNull();
});

test("navigateWithTransition: das geteilte Element wandert vom Link ins Ziel, danach ist alles aufgeräumt", async () => {
  const { fakeWin, finishers, updates } = morphWin();
  const card = document.createElement("a");
  card.setAttribute("data-vt-morph", "tournament-cup");
  document.body.appendChild(card);
  const head = document.createElement("div");
  head.setAttribute("data-vt-morph", "tournament-cup");
  try {
    navigateWithTransition(fakeWin, "/tournaments/cup", () => {
      // Die neue Seite ersetzt die Karte durch den Kopf.
      card.remove();
      document.body.appendChild(head);
    }, { morph: "tournament-cup", back: true });
    const root = fakeWin.document.documentElement;
    expect(card.style.viewTransitionName).toBe(MORPH_NAME);
    expect(root.classList.contains("tls-vt-back")).toBe(true);
    expect(routeCommitted("/tournaments/cup")).toBe(true);
    await expect(updates[0]).resolves.toBe(true);
    expect(card.style.viewTransitionName).toBe("");
    expect(head.style.viewTransitionName).toBe(MORPH_NAME);
    finishers[0]();
    await updates[0];
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(head.style.viewTransitionName).toBe("");
    expect(root.classList.contains("tls-vt")).toBe(false);
    expect(root.classList.contains("tls-vt-back")).toBe(false);
  } finally {
    head.remove();
    card.remove();
  }
});

test("navigateWithTransition: fehlt das Ziel, bleibt es beim Überblenden", async () => {
  const { fakeWin, finishers, updates } = morphWin();
  const card = document.createElement("a");
  card.setAttribute("data-vt-morph", "player-leo");
  document.body.appendChild(card);
  try {
    navigateWithTransition(fakeWin, "/u/leo", () => card.remove(), { morph: "player-leo" });
    expect(fakeWin.document.documentElement.classList.contains("tls-vt-back")).toBe(false);
    routeCommitted("/u/leo");
    await expect(updates[0]).resolves.toBe(true);
    expect(card.style.viewTransitionName).toBe("");
    finishers[0]();
  } finally {
    card.remove();
  }
});

test("navigateWithTransition: ein neuer Klick bricht den laufenden Übergang ab, die Klassen gehören dem neuen", async () => {
  const { fakeWin, finishers, skipped } = morphWin();
  const root = fakeWin.document.documentElement;
  navigateWithTransition(fakeWin, "/teams", () => {});
  navigateWithTransition(fakeWin, "/news", () => {}, { back: true });
  expect(skipped).toEqual([0]);
  await new Promise((resolve) => setTimeout(resolve, 0));
  // Das Ende des ersten räumt nicht die Klassen des zweiten weg.
  expect(root.classList.contains("tls-vt")).toBe(true);
  expect(root.classList.contains("tls-vt-back")).toBe(true);
  routeCommitted("/news");
  finishers[1]();
  await new Promise((resolve) => setTimeout(resolve, 0));
  expect(root.classList.contains("tls-vt")).toBe(false);
});

test("navigateWithTransition: steht dasselbe Turnier zweimal auf der Seite, wächst die angeklickte Karte", async () => {
  const { fakeWin, finishers, updates } = morphWin();
  const featured = document.createElement("a");
  featured.setAttribute("href", "/tournaments/cup");
  featured.setAttribute("data-vt-morph", "tournament-cup");
  const listed = document.createElement("a");
  listed.setAttribute("href", "/tournaments/cup");
  const media = document.createElement("div");
  media.setAttribute("data-vt-morph", "tournament-cup");
  listed.appendChild(media);
  document.body.append(featured, listed);
  try {
    const source = morphSource({ target: media });
    expect(source).toBe(media);
    expect(morphSource({ target: featured })).toBe(featured);
    navigateWithTransition(fakeWin, "/tournaments/cup", () => {}, { morph: "tournament-cup", source });
    expect(media.style.viewTransitionName).toBe(MORPH_NAME);
    expect(featured.style.viewTransitionName).toBe("");
    routeCommitted("/tournaments/cup");
    await updates[0];
    finishers[0]();
  } finally {
    featured.remove();
    listed.remove();
  }
});
