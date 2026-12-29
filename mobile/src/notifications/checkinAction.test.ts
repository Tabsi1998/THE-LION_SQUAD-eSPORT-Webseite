import { CHECKIN_CATEGORY, checkinTournamentId, setupCheckinCategory } from "./checkinAction";

// „Jetzt einchecken“ in der Check-in-Meldung (#1165): der Knopf öffnet die App, eingecheckt wird dort - nicht vom
// Sperrbildschirm (Entscheidung vom 07.12.2026).

function response(action: string, meta: Record<string, unknown> = { tournament_id: "t-1", checkin_action: true }) {
  return {
    actionIdentifier: action,
    notification: { request: { identifier: "push-1", content: { data: { kind: "tournament_checkin", url: "/tournaments/cup", meta } } } },
  };
}

test("legt den Knopf „Jetzt einchecken“ an, der die App öffnet", async () => {
  const mod = { setNotificationCategoryAsync: jest.fn(async () => undefined) };
  await setupCheckinCategory(mod);
  expect(mod.setNotificationCategoryAsync).toHaveBeenCalledWith(CHECKIN_CATEGORY, [
    { identifier: "checkin", buttonTitle: "Jetzt einchecken", options: { opensAppToForeground: true } },
  ]);
  // Ein altes Modul ohne Kategorien und ein Fehler beim Anlegen stören nicht.
  await expect(setupCheckinCategory({})).resolves.toBeUndefined();
  await expect(setupCheckinCategory({ setNotificationCategoryAsync: jest.fn(async () => { throw new Error("x"); }) })).resolves.toBeUndefined();
});

test("nur der Knopf zählt - ein Tipp auf die Meldung öffnet nur das Turnier", () => {
  expect(checkinTournamentId(response("checkin"))).toBe("t-1");
  expect(checkinTournamentId(response("expo.modules.notifications.actions.DEFAULT"))).toBeNull();
  expect(checkinTournamentId(response("checkin", { tournament_id: "../admin" }))).toBeNull();
  expect(checkinTournamentId(null)).toBeNull();
});
