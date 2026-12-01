import { TOUR_KEYS, TOUR_STEPS, findTarget } from "./steps";

// Schritte des Rundgangs (#2690): dieselben Schlüssel wie am Server, je Schritt Text und Weg; hervorgehoben wird das erste
// sichtbare Ziel - am PC die Kopfzeile, am Handy die Leiste.

test("sechs Schritte mit denselben Schlüsseln wie am Server", () => {
  expect(TOUR_KEYS).toEqual(["profile", "events", "tournaments", "achievements", "app", "notifications"]);
  for (const step of TOUR_STEPS) {
    expect(step.title && step.text && step.path.length).toBeTruthy();
    expect(step.text.length).toBeLessThan(160);
  }
});

function probe(testId, rect) {
  const node = document.createElement("a");
  node.setAttribute("data-testid", testId);
  node.getBoundingClientRect = () => ({ width: 0, height: 0, left: 0, top: 0, right: 0, bottom: 0, ...rect });
  document.body.appendChild(node);
  return node;
}

afterEach(() => { document.body.innerHTML = ""; });

test("das erste sichtbare Ziel gilt - versteckte und außerhalb liegende zählen nicht", () => {
  const profile = TOUR_STEPS[0];
  expect(findTarget(profile)).toBeNull();
  probe("nav-user", { width: 0, height: 0 });
  const bottom = probe("bottom-nav-profile", { width: 60, height: 64, left: 300, top: 700, right: 360, bottom: 764 });
  expect(findTarget(profile)).toBe(bottom);
  document.body.innerHTML = "";
  probe("nav-user", { width: 100, height: 40, left: 2000, top: 20, right: 2100, bottom: 60 });
  expect(findTarget(profile)).toBeNull();
  expect(findTarget(TOUR_STEPS.find((step) => step.key === "app"))).toBeNull();
});
