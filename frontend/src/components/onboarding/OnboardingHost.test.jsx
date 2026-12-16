import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";

// Wann der Rundgang kommt (#2690): von selbst einmal für neue Konten, nie auf Seiten der Verwaltung oder der Anmeldung;
// sonst über „Rundgang wiederholen“ bzw. den Hinweis in Mein Bereich. Der Rundgang selbst ist hier ein Platzhalter.

const authState = { user: null };
vi.mock("@/context/AuthContext", () => ({ useOptionalAuth: () => authState }));
vi.mock("@/components/onboarding/OnboardingTour", () => ({
  OnboardingTour: ({ onClose }) => <button type="button" data-testid="tour-stub" onClick={onClose}>Rundgang</button>,
}));

const { OnboardingHost } = await import("./OnboardingHost");
const { startOnboarding } = await import("@/lib/onboarding");

function renderAt(path) {
  return render(<MemoryRouter initialEntries={[path]}><OnboardingHost /></MemoryRouter>);
}

beforeEach(() => { authState.user = null; });

test("neues Konto: kommt von selbst - und schließt sich wieder", async () => {
  authState.user = { id: "u1", onboarding_auto: true };
  renderAt("/dashboard");
  expect(await screen.findByTestId("tour-stub")).toBeInTheDocument();
  await userEvent.click(screen.getByTestId("tour-stub"));
  expect(screen.queryByTestId("tour-stub")).toBeNull();
});

test("still in der Verwaltung und bei älteren oder schon gesehenen Konten", async () => {
  authState.user = { id: "u1", onboarding_auto: true };
  const admin = renderAt("/admin/events");
  await act(async () => {});
  expect(screen.queryByTestId("tour-stub")).toBeNull();
  admin.unmount();
  for (const user of [{ id: "u2" }, { id: "u3", onboarding_auto: true, onboarding_seen_at: "2026-12-01T10:00:00+00:00" }, null]) {
    authState.user = user;
    const view = renderAt("/");
    await act(async () => {});
    expect(screen.queryByTestId("tour-stub")).toBeNull();
    view.unmount();
  }
});

test("„Rundgang wiederholen“ startet ihn für jedes Konto, ohne Konto nicht", async () => {
  authState.user = { id: "u2", onboarding_completed_at: "2026-12-01T10:00:00+00:00" };
  renderAt("/einstellungen/profil");
  expect(screen.queryByTestId("tour-stub")).toBeNull();
  act(() => startOnboarding());
  expect(await screen.findByTestId("tour-stub")).toBeInTheDocument();
});
