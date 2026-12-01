import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

// „Kurzer Rundgang?“ in Mein Bereich (#2690): nur für ältere Konten, die ihn nie gesehen haben - der Server sagt `hint`.
// Starten startet den Rundgang, Schließen merkt der Server. Neue Konten bekommen ihn von selbst, für sie kein Hinweis.

const apiMock = { get: vi.fn(), post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock }));
const authState = { user: { id: "u-alt" }, setUser: vi.fn() };
vi.mock("@/context/AuthContext", () => ({ useOptionalAuth: () => authState }));

const { OnboardingHint, hintPossible } = await import("./OnboardingHint");
const { ONBOARDING_START_EVENT } = await import("@/lib/onboarding");

beforeEach(() => {
  apiMock.get.mockReset();
  apiMock.post.mockReset();
  authState.user = { id: "u-alt" };
  authState.setUser.mockReset();
});

test("steht da, wenn der Server ihn meldet - Starten startet den Rundgang", async () => {
  apiMock.get.mockResolvedValue({ data: { hint: true, auto: false } });
  render(<OnboardingHint />);
  const hint = await screen.findByTestId("onboarding-hint");
  expect(hint).toHaveTextContent("Kurzer Rundgang?");
  expect(apiMock.get).toHaveBeenCalledWith("/users/me/onboarding", { skipInvalidation: true });
  const started = vi.fn();
  window.addEventListener(ONBOARDING_START_EVENT, started);
  await userEvent.click(screen.getByTestId("onboarding-hint-start"));
  window.removeEventListener(ONBOARDING_START_EVENT, started);
  expect(started).toHaveBeenCalledTimes(1);
  // Der Hinweis ist nach dem Start weg - der Rundgang bekommt das Ziel für den Fokus danach mit (Review N5).
  const heading = document.createElement("h1");
  heading.setAttribute("data-mein-bereich-titel", "");
  document.body.appendChild(heading);
  expect(started.mock.calls[0][0].detail.returnTo()).toBe(heading);
  heading.remove();
});

test("Schließen merkt der Server - der Fokus springt auf die Überschrift statt ins Leere", async () => {
  apiMock.get.mockResolvedValue({ data: { hint: true } });
  apiMock.post.mockResolvedValue({ data: { hint: false, hint_closed_at: "2026-12-01T10:00:00+00:00" } });
  const heading = document.createElement("h1");
  heading.setAttribute("data-mein-bereich-titel", "");
  heading.setAttribute("tabindex", "-1");
  document.body.appendChild(heading);
  render(<OnboardingHint />);
  await userEvent.click(await screen.findByTestId("onboarding-hint-close"));
  expect(screen.queryByTestId("onboarding-hint")).toBeNull();
  await waitFor(() => expect(document.activeElement).toBe(heading));
  heading.remove();
  expect(apiMock.post).toHaveBeenCalledWith("/users/me/onboarding/hint/close", null, { skipInvalidation: true });
  await waitFor(() => expect(authState.setUser).toHaveBeenCalled());
  expect(authState.setUser.mock.calls[0][0]({ id: "u-alt" }).onboarding_hint_closed_at).toBe("2026-12-01T10:00:00+00:00");
});

test("kein Hinweis für neue, schon gesehene oder geschlossene Konten - und keiner, wenn der Server nein sagt", async () => {
  for (const user of [{ id: "u1", onboarding_auto: true }, { id: "u1", onboarding_seen_at: "x" }, { id: "u1", onboarding_completed_at: "x" }, { id: "u1", onboarding_hint_closed_at: "x" }, null]) {
    expect(hintPossible(user)).toBe(false);
  }
  authState.user = { id: "u1", onboarding_auto: true };
  const view = render(<OnboardingHint />);
  expect(apiMock.get).not.toHaveBeenCalled();
  view.unmount();
  authState.user = { id: "u-alt" };
  apiMock.get.mockResolvedValue({ data: { hint: false } });
  render(<OnboardingHint />);
  await waitFor(() => expect(apiMock.get).toHaveBeenCalled());
  expect(screen.queryByTestId("onboarding-hint")).toBeNull();
});
