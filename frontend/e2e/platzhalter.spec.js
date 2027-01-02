const { test, expect } = require("@playwright/test");
const { BRACKET, REGISTRATIONS, mockApi, settle } = require("./bildvergleich/platzhalter-daten");

// Platzhalter-Bilder (#1319): dieselbe Person ohne Foto trägt in Spielerliste und Turnierbaum dieselben zwei Buchstaben
// und dieselbe Farbe, Vereinsmitglieder in der Spielerliste die kleine Krone. Ein Team ohne Logo bekommt seine Farbe aus
// dem Namen, nicht aus dem Konto, das es angemeldet hat. Die Bilder dazu vergleicht e2e/bildvergleich/platzhalter.spec.js.
// Alle Namen und Daten sind erfunden.

// Ein Team ohne Logo, angemeldet von NeonFalke (u1): Buchstaben und Farbe kommen aus dem Teamnamen.
const TEAM = { id: "r5", team_id: "team1", display_name: "Morgen Rot", status: "approved", user_id: "u1", user: { id: "u1", username: "neonfalke", display_name: "NeonFalke" } };
const WITH_TEAM = {
  ...BRACKET,
  registrations: [...REGISTRATIONS, TEAM],
  matches_v2: [
    ...BRACKET.matches_v2,
    { id: "m4", section: "WB", round: 1, order: 2, match_key: "WA3", status: "scheduled", slots: [{ slot: 1, registration_id: "r5", status: "filled" }, { slot: 2, registration_id: null, status: "empty" }], results: [] },
  ],
};

test.beforeEach(async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
});

test("Spielerliste: zwei Buchstaben auf der Farbe des Kontos, Krone nur bei Mitgliedern", async ({ page }) => {
  await mockApi(page);
  await page.goto("/players");
  await settle(page, page.getByTestId("player-card-kartkoenigin"));
  await expect(page.getByTestId("player-avatar-neonfalke-initials")).toHaveText("NF");
  await expect(page.getByTestId("player-avatar-neonfalke-initials")).toHaveAttribute("data-tone", "tuerkis");
  await expect(page.getByTestId("player-avatar-kiwi-initials")).toHaveText("KI");
  await expect(page.getByTestId("player-avatar-kiwi-initials")).toHaveAttribute("data-tone", "sand");
  await expect(page.getByTestId("player-avatar-neonfalke-crown")).toBeVisible();
  await expect(page.getByTestId("player-avatar-kartkoenigin-crown")).toBeVisible();
  await expect(page.getByTestId("player-avatar-kiwi-crown")).toHaveCount(0);
  await expect(page.getByTestId("player-avatar-oelfan-crown")).toHaveCount(0);
});

test("Turnierbaum: dieselben Buchstaben und Farben, Teams und Gäste nach Namen, freie Plätze gestrichelt", async ({ page }) => {
  await mockApi(page, { bracket: WITH_TEAM });
  await page.goto("/tournaments/sommer-cup/bracket");
  const first = page.getByTestId("bracket-match-v2-m1");
  await settle(page, first);
  const letters = first.getByTestId("bracket-initials-initials");
  await expect(letters.first()).toHaveText("NF");
  await expect(letters.first()).toHaveAttribute("data-tone", "tuerkis");
  await expect(letters.nth(1)).toHaveText("KI");
  await expect(letters.nth(1)).toHaveAttribute("data-tone", "sand");
  // Keine Krone im Baum: die Mitgliedschaft ist dort nicht sichtbar.
  await expect(page.locator("[data-testid='bracket-initials-crown']")).toHaveCount(0);
  // Gast ohne Konto: Farbe aus dem Namen.
  const guest = page.getByTestId("bracket-match-v2-m2").getByTestId("bracket-initials-initials").nth(1);
  await expect(guest).toHaveText("GQ");
  await expect(guest).toHaveAttribute("data-tone", "blau");
  // Team: Buchstaben und Farbe aus dem Teamnamen („Morgen Rot“ = Sand), nicht Türkis wie das Konto u1, das es
  // angemeldet hat. Der freie Platz daneben bleibt ein gestrichelter Kreis ohne Buchstaben.
  const team = page.getByTestId("bracket-match-v2-m4");
  await expect(team.getByTestId("bracket-initials-initials")).toHaveText("MR");
  await expect(team.getByTestId("bracket-initials-initials")).toHaveAttribute("data-tone", "sand");
  await expect(team.getByTestId("bracket-initials")).toHaveCount(1);
});

test("Teilnehmer: dieselben Buchstaben und Farben wie in Spielerliste und Baum, ohne Krone", async ({ page }) => {
  await mockApi(page);
  await page.goto("/tournaments/sommer-cup");
  const neon = page.getByTestId("participant-avatar-r1-initials");
  await settle(page, neon);
  await expect(neon).toHaveText("NF");
  await expect(neon).toHaveAttribute("data-tone", "tuerkis");
  await expect(page.getByTestId("participant-avatar-r2-initials")).toHaveAttribute("data-tone", "sand");
  await expect(page.getByTestId("participant-avatar-r4-initials")).toHaveText("GQ");
  await expect(page.getByTestId("participant-avatar-r4-initials")).toHaveAttribute("data-tone", "blau");
  await expect(page.locator("[data-testid^='participant-avatar-'][data-testid$='-crown']")).toHaveCount(0);
});
