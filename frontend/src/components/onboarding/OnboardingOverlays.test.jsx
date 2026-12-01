import { Profiler, useState } from "react";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";

// Nie zwei Fenster (#2690, Review M1): Die Kronen-Feier wartet, bis der Rundgang zu ist. Die Abstimmung hat Vorrang - der
// Rundgang pausiert ohne Abschluss und geht danach beim selben Schritt weiter. Gezählt wird bei jedem Zeichnen (Profiler):
// nie mehr als ein Fenster mit aria-modal.

const apiMock = { get: vi.fn(), post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatApiError: (detail) => detail || "" }));
const authState = { user: { id: "u-neu", onboarding_auto: true }, setUser: vi.fn(), isClubMember: true };
vi.mock("@/context/AuthContext", () => ({ useAuth: () => authState, useOptionalAuth: () => authState }));
vi.mock("@/components/tls/CookieConsent", () => ({ useCookieConsent: () => ({ hasChoice: true }) }));
vi.mock("@/hooks/useApiInvalidation", () => ({ useApiInvalidation: () => {} }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const { OnboardingTour } = await import("./OnboardingTour");
const { CrownCelebration } = await import("@/components/tls/CrownCelebration");
const { BallotPopup } = await import("@/components/tls/BallotPopup");
const { resetOverlays } = await import("@/lib/overlayGate");

const BALLOT = {
  id: 7, meeting: "Generalversammlung 2026", item: 3, kind_label: "Beschluss", question: "Entlastung des Vorstands", secret: false, can_vote: true,
  options: [{ code: "yes", label: "Ja" }, { code: "no", label: "Nein" }], rights: [{ right_id: 1012, for: "self", name: "", state: "open", can_use: true }],
};
const SHOW = { timeout: 3000 };

let most = 0;
const count = () => { most = Math.max(most, document.querySelectorAll('[aria-modal="true"]').length); };

// Wie OnboardingHost: Geschlossen heißt weg.
function Stage({ ballot = false, onClose }) {
  const [tour, setTour] = useState(true);
  return (
    <MemoryRouter>
      <Profiler id="overlays" onRender={count}>
        {tour ? <OnboardingTour onClose={() => { setTour(false); onClose?.(); }} /> : null}
        <CrownCelebration />
        {ballot ? <BallotPopup /> : null}
      </Profiler>
    </MemoryRouter>
  );
}

beforeEach(() => {
  most = 0;
  apiMock.get.mockReset();
  apiMock.post.mockReset();
  apiMock.post.mockResolvedValue({ data: { seen_at: "s" } });
  apiMock.get.mockResolvedValue({ data: { available: true, ballots: [BALLOT], live: true, poll_seconds: 0 } });
});

afterEach(() => resetOverlays());

test("die Kronen-Feier wartet, bis der Rundgang zu ist - dann erst läuft ihre Zeit", async () => {
  const user = userEvent.setup();
  const onClose = vi.fn();
  render(<Stage onClose={onClose} />);
  await screen.findByTestId("onboarding-card", undefined, SHOW);
  act(() => { window.dispatchEvent(new CustomEvent("tls-crown-celebration", { detail: { variant: "gold", label: "Probe" } })); });
  await act(async () => { await new Promise((resolve) => setTimeout(resolve, 400)); });
  expect(screen.queryByTestId("crown-celebration-overlay")).toBeNull();
  expect(screen.getByTestId("onboarding-card")).toBeInTheDocument();
  await user.click(screen.getByTestId("onboarding-skip"));
  await waitFor(() => expect(onClose).toHaveBeenCalled());
  expect(await screen.findByTestId("crown-celebration-overlay", undefined, SHOW)).toBeInTheDocument();
  expect(screen.queryByTestId("onboarding-card")).toBeNull();
  expect(most).toBe(1);
});

test("die Abstimmung hat Vorrang: der Rundgang pausiert ohne Abschluss und geht beim selben Schritt weiter", async () => {
  const user = userEvent.setup();
  const view = render(<Stage onClose={vi.fn()} />);
  await screen.findByTestId("onboarding-card", undefined, SHOW);
  await user.click(screen.getByTestId("onboarding-next"));
  await user.click(screen.getByTestId("onboarding-next"));
  expect(screen.getByTestId("onboarding-progress")).toHaveTextContent("3 von 6");
  view.rerender(<Stage ballot onClose={vi.fn()} />);
  expect(await screen.findByTestId("ballot-popup", undefined, SHOW)).toBeInTheDocument();
  expect(screen.queryByTestId("onboarding-card")).toBeNull();
  await user.click(screen.getByTestId("ballot-popup-later"));
  expect(await screen.findByTestId("onboarding-card", undefined, SHOW)).toBeInTheDocument();
  expect(screen.getByTestId("onboarding-progress")).toHaveTextContent("3 von 6");
  // Das Band „Abstimmung offen“ wartet, solange der Rundgang steht - es läge sonst unter der Karte.
  expect(screen.queryByTestId("ballot-band")).toBeNull();
  expect(apiMock.post.mock.calls.map(([url]) => url)).not.toContain("/users/me/onboarding/complete");
  expect(most).toBe(1);
});
