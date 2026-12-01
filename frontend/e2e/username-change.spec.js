const { test, expect } = require("@playwright/test");

// Benutzername ändern (#2700, Entscheidung Fabian Runde 4): in den Grunddaten mit Rückfrage, höchstens alle 30 Tage; der
// alte Profil-Link /u/alt führt zum neuen Namen. Der nachgestellte Server verhält sich wie der echte (PUT
// /users/me/username setzt Namen und Zeitpunkt, /users/public/<alt> liefert das Profil mit dem neuen Namen). Nur erfundene
// Daten.

const START = {
  id: "u-wechsel", username: "morgenfalke", display_name: "Morgenfalke", role: "player", email: "wechsel@example.test",
  privacy_public_profile: true, username_chosen: true, updated_at: "2026-10-01T10:00:00.000000+00:00",
};

async function mockServer(page) {
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000 }));
  });
  const server = { user: { ...START }, changes: [] };
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace(/^\/api/, "");
    const json = (body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path.startsWith("/changes")) return route.abort();
    if (path === "/auth/me") return json(server.user);
    if (path === "/users/me/username" && request.method() === "PUT") {
      const { username } = request.postDataJSON() || {};
      server.changes.push(username);
      if (username.toLowerCase() === "support") return json({ detail: "Benutzername ist reserviert" }, 409);
      server.user = { ...server.user, username, username_changed_at: new Date().toISOString() };
      return json({ username, username_changed_at: server.user.username_changed_at });
    }
    if (path.startsWith("/users/public/")) {
      const asked = decodeURIComponent(path.slice("/users/public/".length)).toLowerCase();
      if (asked === "morgenfalke" || asked === server.user.username.toLowerCase()) {
        return json({ id: server.user.id, username: server.user.username, display_name: server.user.display_name, privacy_public_profile: true,
                      created_at: "2025-03-01T00:00:00Z", stats: {}, teams: [], tournaments: [], f1_bests: [], awards: [], references: { stats: {}, items: [] } });
      }
      return json({ detail: "Spieler nicht gefunden" }, 404);
    }
    if (request.method() !== "GET") return json({ ok: true });
    if (path === "/me/platform-links") return json({ links: [], available: {}, platforms: {} });
    if (path === "/users/me/notification-preferences") return json({});
    const objects = ["/settings/public", "/home/about", "/chats/unread", "/seasonal/active", "/achievements/user/u-wechsel"];
    return json(objects.includes(path) ? {} : []);
  });
  return server;
}

test("Grunddaten: Benutzername ändern mit Rückfrage, danach 30 Tage gesperrt", async ({ page }) => {
  const server = await mockServer(page);
  await page.goto("/profile?tab=basic");
  const field = page.getByTestId("profile-username");
  await expect(page.getByTestId("profile-username-current")).toHaveText("morgenfalke");
  await expect(page.getByTestId("profile-username-hint")).toContainText("höchstens alle 30 Tage");

  // Reserviert: das Nein des Servers steht im Dialog, die Eingabe bleibt; ein anderer Name geht im selben Dialog.
  await page.getByTestId("profile-username-change").click();
  const input = page.getByTestId("confirm-dialog-input");
  await expect(page.getByTestId("confirm-dialog")).toContainText("Dein alter Profil-Link führt 90 Tage zum neuen Namen");
  await input.fill("Support");
  await page.getByTestId("confirm-dialog-confirm").click();
  await expect(page.getByTestId("confirm-dialog-problem")).toHaveText("Benutzername ist reserviert");
  await expect(input).toHaveValue("Support");

  await input.fill("Abendfalke");
  await page.getByTestId("confirm-dialog-confirm").click();
  await expect(page.getByTestId("confirm-dialog")).toHaveCount(0);
  await expect(page.getByTestId("profile-username-current")).toHaveText("Abendfalke");
  await expect(page.getByTestId("profile-username-change")).toBeDisabled();
  await expect(page.getByTestId("profile-username-hint")).toContainText("Wieder änderbar ab");
  expect(server.changes).toEqual(["Support", "Abendfalke"]);
  await expect(field).toBeVisible();
  // Der Satz beim Anzeigenamen passt zum Benutzernamen (Runde 5).
  await expect(page.getByTestId("profile-display-name-hint")).toContainText("bei Leuten, mit denen du Kontakt hast");
});

test("der alte Profil-Link führt zum neuen Namen", async ({ page }) => {
  const server = await mockServer(page);
  server.user = { ...server.user, username: "Abendfalke" };
  await page.goto("/u/morgenfalke");
  await expect(page).toHaveURL(/\/u\/Abendfalke$/);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Morgenfalke");
});
