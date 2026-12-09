import { dmOptions } from "./parts";

// Direktnachrichten (#2173, #2126): die Moderation darf immer schreiben - die Wörter sagen das wie im Web
// (frontend/src/pages/user/profile/constants.js, DIRECT_MESSAGE_PRIVACY). Die Werte bleiben die des Servers.
test("Stufen mit ehrlichen Wörtern, Werte wie am Server", () => {
  expect(dmOptions.map(([value]) => value)).toEqual(["everyone", "friends", "team_members", "club_members", "admins_only", "none"]);
  expect(Object.fromEntries(dmOptions)).toMatchObject({ admins_only: "Nur Moderation und Admins", none: "Niemand außer der Moderation" });
});
