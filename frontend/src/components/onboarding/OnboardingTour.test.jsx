import { useState } from "react";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

// Der Rundgang (#2690): wartet, bis kein anderes Fenster und keine Zeremonie da ist und die Cookie-Wahl getroffen ist; dann ein
// Fenster mit Fokus - sechs Schritte, Weiter/Zurück/Überspringen, Escape überspringt. Erst „Fertig“ meldet den Abschluss; der
// Server sagt, ob ein Erfolg neu ist - dann feiert die Seite ihn.

const apiMock = { get: vi.fn(), post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock }));
const authState = { user: { id: "u-neu", onboarding_auto: true }, setUser: vi.fn() };
vi.mock("@/context/AuthContext", () => ({ useOptionalAuth: () => authState }));
const cookieState = { hasChoice: true };
vi.mock("@/components/tls/CookieConsent", () => ({ useCookieConsent: () => cookieState }));
const toastMock = { success: vi.fn(), error: vi.fn() };
vi.mock("sonner", () => ({ toast: toastMock }));

const { AWARDED_EVENT, OnboardingTour } = await import("./OnboardingTour");
const { TOUR_KEYS, TOUR_STEPS } = await import("./steps");
const { CALENDAR_OVERLAY, TOUR_OVERLAY, claimOverlay, overlayHeld, releaseOverlay, resetOverlays } = await import("@/lib/overlayGate");
const { ceremonyQueue } = await import("@/components/achievements/ceremony/queue");

const SHOW = { timeout: 3000 };

beforeEach(() => {
  apiMock.get.mockReset();
  apiMock.post.mockReset();
  apiMock.post.mockImplementation(async (url) => ({ data: url.endsWith("/complete") ? { seen_at: "s", completed_at: "c", newly_awarded: 1 } : { seen_at: "s" } }));
  authState.setUser.mockReset();
  toastMock.success.mockReset();
  toastMock.error.mockReset();
  cookieState.hasChoice = true;
});

afterEach(() => {
  resetOverlays();
  ceremonyQueue.clear();
  document.querySelectorAll("[data-probe]").forEach((node) => node.remove());
});

async function openTour(onClose = vi.fn()) {
  const view = render(<OnboardingTour onClose={onClose} />);
  await screen.findByTestId("onboarding-card", undefined, SHOW);
  return { ...view, onClose };
}

test("erscheint, merkt „gesehen“ am Server und ist ein Fenster mit Fokus auf „Weiter“", async () => {
  await openTour();
  const card = screen.getByTestId("onboarding-card");
  expect(card).toHaveAttribute("role", "dialog");
  expect(card).toHaveAttribute("aria-modal", "true");
  expect(card).toHaveAttribute("aria-labelledby", "onboarding-title");
  expect(screen.getByTestId("onboarding-title")).toHaveTextContent("Dein Profil");
  expect(screen.getByTestId("onboarding-progress")).toHaveTextContent("1 von 6");
  expect(screen.getByTestId("onboarding-way")).toHaveTextContent("Einstellungen");
  expect(screen.queryByTestId("onboarding-back")).toBeNull();
  expect(document.activeElement).toBe(screen.getByTestId("onboarding-next"));
  expect(overlayHeld(TOUR_OVERLAY)).toBe(true);
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/users/me/onboarding/seen", null, { skipInvalidation: true }));
  await waitFor(() => expect(authState.setUser).toHaveBeenCalled());
  const merged = authState.setUser.mock.calls[0][0]({ id: "u-neu", onboarding_auto: true });
  expect(merged.onboarding_seen_at).toBe("s");
});

test("wartet auf die Cookie-Wahl", async () => {
  cookieState.hasChoice = false;
  const view = render(<OnboardingTour onClose={vi.fn()} />);
  await act(async () => { await new Promise((resolve) => setTimeout(resolve, 900)); });
  expect(screen.queryByTestId("onboarding-card")).toBeNull();
  cookieState.hasChoice = true;
  view.rerender(<OnboardingTour onClose={vi.fn()} />);
  expect(await screen.findByTestId("onboarding-card", undefined, SHOW)).toBeInTheDocument();
});

test("nie zwei Fenster: wartet auf einen anderen Hinweis, eine Zeremonie und ein offenes Fenster", async () => {
  claimOverlay(CALENDAR_OVERLAY);
  act(() => { ceremonyQueue.enqueue({ id: "c1", tiers: [{ code: "a", name: "A", material: "gold", rank: 5 }] }); });
  const modal = document.createElement("div");
  modal.setAttribute("aria-modal", "true");
  modal.setAttribute("data-probe", "");
  document.body.appendChild(modal);
  render(<OnboardingTour onClose={vi.fn()} />);
  await act(async () => { await new Promise((resolve) => setTimeout(resolve, 900)); });
  expect(screen.queryByTestId("onboarding-card")).toBeNull();
  act(() => releaseOverlay(CALENDAR_OVERLAY));
  act(() => { ceremonyQueue.clear(); });
  await act(async () => { await new Promise((resolve) => setTimeout(resolve, 900)); });
  expect(screen.queryByTestId("onboarding-card")).toBeNull();
  modal.remove();
  expect(await screen.findByTestId("onboarding-card", undefined, SHOW)).toBeInTheDocument();
  expect(apiMock.post).toHaveBeenCalledWith("/users/me/onboarding/seen", null, { skipInvalidation: true });
});

test("Weiter, Zurück und die Pfeiltasten führen durch sechs Schritte", async () => {
  const user = userEvent.setup();
  await openTour();
  await user.click(screen.getByTestId("onboarding-next"));
  expect(screen.getByTestId("onboarding-title")).toHaveTextContent("Events");
  expect(screen.getByTestId("onboarding-progress")).toHaveTextContent("2 von 6");
  expect(screen.getByTestId("onboarding-announce")).toHaveTextContent("Schritt 2 von 6: Events.");
  await user.click(screen.getByTestId("onboarding-back"));
  expect(screen.getByTestId("onboarding-title")).toHaveTextContent("Dein Profil");
  await user.keyboard("{ArrowRight}{ArrowRight}");
  expect(screen.getByTestId("onboarding-title")).toHaveTextContent("Turniere");
  await user.keyboard("{ArrowLeft}");
  expect(screen.getByTestId("onboarding-title")).toHaveTextContent("Events");
  for (let i = 0; i < 4; i += 1) await user.click(screen.getByTestId("onboarding-next"));
  expect(screen.getByTestId("onboarding-title")).toHaveTextContent(TOUR_STEPS[5].title);
  expect(screen.getByTestId("onboarding-finish")).toHaveTextContent("Fertig");
  // Auf dem letzten Schritt schließt die Pfeiltaste nicht ab - das tut nur „Fertig“.
  await user.keyboard("{ArrowRight}");
  expect(apiMock.post).not.toHaveBeenCalledWith("/users/me/onboarding/complete", expect.anything(), expect.anything());
});

test("Überspringen und Escape schließen ohne Abschluss", async () => {
  const user = userEvent.setup();
  for (const leave of [() => user.click(screen.getByTestId("onboarding-skip")), () => user.keyboard("{Escape}")]) {
    const { onClose, unmount } = await openTour();
    await user.click(screen.getByTestId("onboarding-next"));
    await leave();
    await waitFor(() => expect(onClose).toHaveBeenCalledTimes(1));
    expect(overlayHeld(TOUR_OVERLAY)).toBe(false);
    unmount();
  }
  expect(apiMock.post.mock.calls.map(([url]) => url)).not.toContain("/users/me/onboarding/complete");
});

test("Fertig meldet alle Schritte, feiert den neuen Erfolg und schließt", async () => {
  const user = userEvent.setup();
  const awarded = vi.fn();
  window.addEventListener(AWARDED_EVENT, awarded);
  const { onClose } = await openTour();
  for (let i = 0; i < 5; i += 1) await user.click(screen.getByTestId("onboarding-next"));
  await user.click(screen.getByTestId("onboarding-finish"));
  await waitFor(() => expect(onClose).toHaveBeenCalled());
  window.removeEventListener(AWARDED_EVENT, awarded);
  expect(apiMock.post).toHaveBeenCalledWith("/users/me/onboarding/complete", { steps: TOUR_KEYS }, { skipInvalidation: true });
  expect(awarded).toHaveBeenCalledTimes(1);
  expect(awarded.mock.calls[0][0].detail).toEqual({ count: 1, source: "onboarding" });
  expect(toastMock.success).not.toHaveBeenCalled();
});

test("schon einmal abgeschlossen: kein neuer Erfolg, nur eine ruhige Meldung - und ein Fehler lässt ihn offen", async () => {
  const user = userEvent.setup();
  apiMock.post.mockImplementation(async (url) => {
    if (url.endsWith("/complete")) throw new Error("offline");
    return { data: { seen_at: "s" } };
  });
  const { onClose } = await openTour();
  for (let i = 0; i < 5; i += 1) await user.click(screen.getByTestId("onboarding-next"));
  await user.click(screen.getByTestId("onboarding-finish"));
  await waitFor(() => expect(toastMock.error).toHaveBeenCalledWith("Das hat nicht geklappt. Versuch es noch einmal."));
  expect(onClose).not.toHaveBeenCalled();
  expect(screen.getByTestId("onboarding-finish")).not.toBeDisabled();
  apiMock.post.mockImplementation(async () => ({ data: { completed_at: "c", newly_awarded: 0 } }));
  await user.click(screen.getByTestId("onboarding-finish"));
  await waitFor(() => expect(onClose).toHaveBeenCalled());
  expect(toastMock.success).toHaveBeenCalledWith("Rundgang beendet.", expect.objectContaining({ description: expect.stringContaining("Grunddaten") }));
});

test("die Seite steht still, solange der Rundgang offen ist - und eine Kopfzeile, die sich noch setzt, wird nachgemessen (Review N3)", async () => {
  const user = userEvent.setup();
  const header = document.createElement("header");
  header.setAttribute("data-testid", "site-header");
  header.setAttribute("data-probe", "");
  const target = document.createElement("button");
  target.setAttribute("data-testid", "nav-user");
  let top = 20;
  target.getBoundingClientRect = () => ({ left: 900, top, right: 1000, bottom: top + 40, width: 100, height: 40, x: 900, y: top, toJSON: () => ({}) });
  header.appendChild(target);
  document.body.appendChild(header);
  const { onClose } = await openTour();
  expect(document.documentElement).toHaveAttribute("data-tour-open");
  const spot = () => screen.getByTestId("onboarding-ring").parentElement.style.transform;
  const before = spot();
  // Die Kopfzeile wird flacher (Übergang am Ende) - ohne Scroll-Ereignis muss der Ring trotzdem mitgehen.
  top = 12;
  act(() => { header.dispatchEvent(new Event("transitionend", { bubbles: true })); });
  await waitFor(() => expect(spot()).not.toBe(before));
  expect(spot()).toContain("6px");
  await user.click(screen.getByTestId("onboarding-skip"));
  await waitFor(() => expect(onClose).toHaveBeenCalled());
  expect(document.documentElement).not.toHaveAttribute("data-tour-open");
});

test("ist der Auslöser weg (Hinweis in Mein Bereich), landet der Fokus danach auf einem sinnvollen Ziel (Review N5)", async () => {
  const user = userEvent.setup();
  const heading = document.createElement("h1");
  heading.setAttribute("tabindex", "-1");
  heading.setAttribute("data-mein-bereich-titel", "");
  heading.setAttribute("data-probe", "");
  heading.textContent = "Mein Bereich";
  const trigger = document.createElement("button");
  trigger.setAttribute("data-probe", "");
  trigger.textContent = "Rundgang starten";
  document.body.append(heading, trigger);
  trigger.focus();
  function Stage() {
    const [open, setOpen] = useState(true);
    return open ? <OnboardingTour onClose={() => setOpen(false)} /> : null;
  }
  render(<Stage />);
  await screen.findByTestId("onboarding-card", undefined, SHOW);
  // Der Hinweis verschwindet, sobald der Rundgang erschienen ist - mit ihm der Knopf, von dem aus er gestartet wurde.
  trigger.remove();
  await user.keyboard("{Escape}");
  await waitFor(() => expect(screen.queryByTestId("onboarding-card")).toBeNull());
  await waitFor(() => expect(document.activeElement).toBe(heading));
});

test("der Ring bleibt im Fenster, auch wenn der Bereich am Rand liegt (Review N4)", async () => {
  const target = document.createElement("button");
  target.setAttribute("data-testid", "nav-user");
  target.setAttribute("data-probe", "");
  // jsdom: 1024 × 768 - der Bereich stößt oben und rechts an den Rand.
  target.getBoundingClientRect = () => ({ left: 940, top: 0, right: 1024, bottom: 40, width: 84, height: 40, x: 940, y: 0, toJSON: () => ({}) });
  document.body.appendChild(target);
  await openTour();
  const spot = screen.getByTestId("onboarding-ring").parentElement;
  const [x, y] = spot.style.transform.match(/-?\d+(?:\.\d+)?px/g).map((value) => Number.parseFloat(value));
  const w = Number.parseFloat(spot.style.width);
  const h = Number.parseFloat(spot.style.height);
  // Der Ring zeichnet 2 px außen herum - so bleibt er ganz zu sehen.
  expect(x).toBeGreaterThanOrEqual(2);
  expect(y).toBeGreaterThanOrEqual(2);
  expect(x + w).toBeLessThanOrEqual(1024 - 2);
  expect(y + h).toBeLessThanOrEqual(768 - 2);
  expect(w).toBeGreaterThan(80);
});

test("ein sichtbarer Bereich leuchtet auf - ohne Ziel steht nur die Karte", async () => {
  const target = document.createElement("button");
  target.setAttribute("data-testid", "nav-user");
  target.setAttribute("data-probe", "");
  target.getBoundingClientRect = () => ({ left: 900, top: 20, right: 1000, bottom: 60, width: 100, height: 40, x: 900, y: 20, toJSON: () => ({}) });
  document.body.appendChild(target);
  await openTour();
  expect(screen.getByTestId("onboarding-ring")).toBeInTheDocument();
  expect(screen.getByTestId("onboarding-tour").querySelector(".tls-tour__dim")).toHaveAttribute("data-on", "0");
  // Die Spitze zeigt zum Bereich - sie liegt neben der Karte, nicht in ihr: Die Karte scrollt (overflow) und schnitte sie
  // sonst ab (Review M2).
  const caret = document.querySelector(".tls-tour__caret");
  expect(caret).not.toBeNull();
  expect(caret.dataset.side).toBe("top");
  expect(screen.getByTestId("onboarding-card").contains(caret)).toBe(false);
  expect(caret.parentElement.classList.contains("tls-tour__place")).toBe(true);
  await userEvent.click(screen.getByTestId("onboarding-next"));
  expect(screen.queryByTestId("onboarding-ring")).toBeNull();
  expect(screen.getByTestId("onboarding-tour").querySelector(".tls-tour__dim")).toHaveAttribute("data-on", "1");
});
