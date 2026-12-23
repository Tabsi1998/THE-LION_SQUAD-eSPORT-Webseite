import {
  CHECKIN_CATEGORY,
  CHECKIN_DONE_TITLE,
  CHECKIN_FAILED_TITLE,
  checkinTournamentId,
  runCheckinAction,
  setupCheckinCategory,
} from "./checkinAction";

// Check-in direkt aus der Benachrichtigung (#1165): ein Tipp checkt ein, die Meldung sagt danach „Eingecheckt ✓“.

const mockPost = jest.fn();
jest.mock("../lib/api", () => ({
  api: { post: (...args: unknown[]) => mockPost(...args) },
  errorMessage: (error: { response?: { data?: { detail?: string } } }, fallback: string) =>
    error?.response?.data?.detail || fallback,
}));

function notifications() {
  return {
    setNotificationCategoryAsync: jest.fn(async () => undefined),
    dismissNotificationAsync: jest.fn(async () => undefined),
    scheduleNotificationAsync: jest.fn(async () => "lokal"),
  };
}

function response(action: string, meta: Record<string, unknown> = { tournament_id: "t-1", tournament_title: "Cup", checkin_action: true }) {
  return {
    actionIdentifier: action,
    notification: {
      request: {
        identifier: "push-1",
        content: { data: { kind: "tournament_checkin", url: "/tournaments/cup", account: "abc", meta } },
      },
    },
  };
}

beforeEach(() => {
  mockPost.mockReset();
});

test("legt die Aktion „Jetzt einchecken“ an, ohne die App zu öffnen", async () => {
  const mod = notifications();
  await setupCheckinCategory(mod);
  expect(mod.setNotificationCategoryAsync).toHaveBeenCalledWith(CHECKIN_CATEGORY, [
    { identifier: "checkin", buttonTitle: "Jetzt einchecken", options: { opensAppToForeground: false } },
  ]);
  // Ein altes Modul ohne Kategorien stört nicht.
  await expect(setupCheckinCategory({})).resolves.toBeUndefined();
});

test("nur der Knopf zählt - ein Tipp auf die Meldung öffnet weiter das Turnier", () => {
  expect(checkinTournamentId(response("checkin"))).toBe("t-1");
  expect(checkinTournamentId(response("expo.modules.notifications.actions.DEFAULT"))).toBeNull();
  expect(checkinTournamentId(response("checkin", { tournament_id: "../admin" }))).toBeNull();
  expect(checkinTournamentId(null)).toBeNull();
});

test("Erfolg: eingecheckt, die Meldung wird durch „Eingecheckt ✓“ ersetzt", async () => {
  mockPost.mockResolvedValue({ data: { ok: true, idempotent_replay: false } });
  const mod = notifications();
  expect(await runCheckinAction(mod, response("checkin"))).toBe("checked_in");
  expect(mockPost).toHaveBeenCalledWith("/tournaments/t-1/checkin");
  expect(mod.dismissNotificationAsync).toHaveBeenCalledWith("push-1");
  const shown = (mod.scheduleNotificationAsync.mock.calls[0] as unknown[])[0] as { content: Record<string, unknown> };
  expect(shown.content.title).toBe(CHECKIN_DONE_TITLE);
  expect(shown.content.body).toBe("Cup");
  expect(shown.content).not.toHaveProperty("categoryIdentifier");
  expect(shown.content.data).toMatchObject({ url: "/tournaments/cup", account: "abc" });
});

test("schon eingecheckt (zweiter Tipp, Co-Kapitän war schneller): auch „Eingecheckt ✓“", async () => {
  mockPost.mockResolvedValue({ data: { ok: true, idempotent_replay: true } });
  const mod = notifications();
  expect(await runCheckinAction(mod, response("checkin"))).toBe("checked_in");
  const shown = (mod.scheduleNotificationAsync.mock.calls[0] as unknown[])[0] as { content: Record<string, unknown> };
  expect(shown.content.title).toBe(CHECKIN_DONE_TITLE);
});

test("Fehler: „Check-in nicht möglich – tippen für Details“ mit dem Grund", async () => {
  mockPost.mockRejectedValue({ response: { status: 409, data: { detail: "Der Check-in ist beendet – bitte bei der Turnierleitung melden." } } });
  const mod = notifications();
  expect(await runCheckinAction(mod, response("checkin"))).toBe("failed");
  const shown = (mod.scheduleNotificationAsync.mock.calls[0] as unknown[])[0] as { content: Record<string, unknown> };
  expect(shown.content.title).toBe(CHECKIN_FAILED_TITLE);
  expect(shown.content.body).toBe("Der Check-in ist beendet – bitte bei der Turnierleitung melden.");
  expect(shown.content.data).toMatchObject({ url: "/tournaments/cup" });
});

test("ohne Knopf passiert nichts", async () => {
  const mod = notifications();
  expect(await runCheckinAction(mod, response("expo.modules.notifications.actions.DEFAULT"))).toBeNull();
  expect(mockPost).not.toHaveBeenCalled();
  expect(mod.scheduleNotificationAsync).not.toHaveBeenCalled();
});
