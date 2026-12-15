// Rundgang (#2690): wer ihn von selbst sieht, wo er still bleibt, wie er gestartet wird und welche Wege zum Server gehen.

const apiMock = { get: vi.fn(), post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock }));

const {
  ONBOARDING_START_EVENT, closeOnboardingHint, finishOnboarding, loadOnboardingState, markOnboardingSeen, onboardingDue,
  onboardingFields, onboardingQuiet, startOnboarding,
} = await import("./onboarding");

beforeEach(() => {
  apiMock.get.mockReset();
  apiMock.post.mockReset();
});

test("von selbst nur für neue Konten, die ihn nie gesehen haben", () => {
  expect(onboardingDue({ id: "u1", onboarding_auto: true })).toBe(true);
  expect(onboardingDue({ id: "u1" })).toBe(false);
  expect(onboardingDue({ id: "u1", onboarding_auto: false })).toBe(false);
  expect(onboardingDue({ id: "u1", onboarding_auto: true, onboarding_seen_at: "2026-12-01T10:00:00+00:00" })).toBe(false);
  expect(onboardingDue({ id: "u1", onboarding_auto: true, onboarding_completed_at: "2026-12-01T10:00:00+00:00" })).toBe(false);
  expect(onboardingDue(null)).toBe(false);
  expect(onboardingDue({ onboarding_auto: true })).toBe(false);
});

test("still in Verwaltung, Anzeigen, Anmeldung und Einwilligung - sonst überall", () => {
  for (const path of ["/admin", "/admin/events", "/display/event/1", "/print/events/x", "/setup", "/consent", "/login", "/register", "/verify-email", "/reset-password"]) {
    expect(onboardingQuiet(path)).toBe(true);
  }
  for (const path of ["/", "/dashboard", "/events", "/einstellungen", "/einstellungen/profil", "/tournaments/cup", "/administration-news"]) {
    expect(onboardingQuiet(path)).toBe(false);
  }
});

test("starten ist ein Ereignis für den Host", () => {
  const seen = vi.fn();
  window.addEventListener(ONBOARDING_START_EVENT, seen);
  startOnboarding();
  window.removeEventListener(ONBOARDING_START_EVENT, seen);
  expect(seen).toHaveBeenCalledTimes(1);
});

test("die Antwort des Servers kommt als Felder ins Konto", () => {
  expect(onboardingFields({ seen_at: "a", completed_at: null, hint_closed_at: "c" })).toEqual({ onboarding_seen_at: "a", onboarding_completed_at: null, onboarding_hint_closed_at: "c" });
  expect(onboardingFields(null)).toEqual({});
});

test("die Wege zum Server", async () => {
  apiMock.get.mockResolvedValue({ data: { auto: false, hint: true } });
  apiMock.post.mockResolvedValue({ data: { seen_at: "x" } });
  expect(await loadOnboardingState()).toEqual({ auto: false, hint: true });
  expect(apiMock.get).toHaveBeenCalledWith("/users/me/onboarding", { skipInvalidation: true });
  await markOnboardingSeen();
  await closeOnboardingHint();
  await finishOnboarding(["profile", "events"]);
  expect(apiMock.post.mock.calls).toEqual([
    ["/users/me/onboarding/seen", null, { skipInvalidation: true }],
    ["/users/me/onboarding/hint/close", null, { skipInvalidation: true }],
    ["/users/me/onboarding/complete", { steps: ["profile", "events"] }, { skipInvalidation: true }],
  ]);
  apiMock.get.mockResolvedValue({ data: [] });
  expect(await loadOnboardingState()).toBeNull();
});
