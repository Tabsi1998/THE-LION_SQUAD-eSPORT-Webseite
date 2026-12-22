import { emptySocial, linkBody, periodParams, publicLinkUrl, settingsBody, socialState, toggleHidden } from "@/lib/mediadaten";

test("Zeitraum: Vorgaben ohne Tage, frei mit von und bis", () => {
  expect(periodParams({ preset: "jahr", von: "2026-01-01", bis: "2026-02-01" })).toEqual({ zeitraum: "jahr" });
  expect(periodParams({})).toEqual({ zeitraum: "jahr" });
  expect(periodParams({ preset: "frei", von: "2026-01-01", bis: "2026-02-01" })).toEqual({ zeitraum: "frei", von: "2026-01-01", bis: "2026-02-01" });
});

test("Social-Zeilen: leer, alt und in der Zukunft erscheinen nicht", () => {
  const today = "2026-12-16";
  expect(emptySocial(today)).toEqual({ channel: "", followers: "", day: today });
  expect(socialState({ channel: "Instagram", followers: 10, day: "2026-12-01" }, today)).toBe("ok");
  expect(socialState({ channel: "Instagram", followers: 10, day: "2026-09-17" }, today)).toBe("ok");
  expect(socialState({ channel: "Instagram", followers: 10, day: "2026-09-16" }, today)).toBe("alt");
  expect(socialState({ channel: "Instagram", followers: 10, day: "2026-12-20" }, today)).toBe("zukunft");
  expect(socialState({ channel: " ", followers: 10, day: today }, today)).toBe("leer");
  expect(socialState({ channel: "TikTok", followers: 0, day: today }, today)).toBe("leer");
});

test("Gespeichert wird nur die Auswahl", () => {
  const body = settingsBody({ intro: "Text", hidden: ["games"], social: [{ channel: " TikTok ", followers: "1234.7", day: "2026-12-01", extra: 1 }] });
  expect(body).toEqual({ intro: "Text", hidden: ["games"], contact_role: "", contact_email: "", social: [{ channel: "TikTok", followers: 1234, day: "2026-12-01" }] });
  expect(settingsBody({ social: Array.from({ length: 12 }, () => ({})) }).social).toHaveLength(8);
});

test("Schalter blenden aus und wieder ein", () => {
  expect(toggleHidden(["games"], "chart", false)).toEqual(["games", "chart"]);
  expect(toggleHidden(["games", "chart"], "games", true)).toEqual(["chart"]);
});

test("Öffentlicher Link: Zeitraum der Seite, 1 bis 90 Tage, volle Adresse", () => {
  expect(linkBody({ zeitraum: "vorjahr" }, "30")).toEqual({ days: 30, preset: "vorjahr" });
  expect(linkBody({ zeitraum: "frei", von: "2026-03-01", bis: "2026-06-30" }, 7)).toEqual({ days: 7, preset: "frei", start: "2026-03-01", end: "2026-06-30" });
  expect(linkBody({}, 500).days).toBe(90);
  expect(linkBody({}, 0).days).toBe(1);
  expect(linkBody({}, "").days).toBe(30);
  expect(linkBody({}, "abc").days).toBe(30);
  expect(publicLinkUrl("/api/mediadaten/blatt.pdf?key=abc", "https://example.test/")).toBe("https://example.test/api/mediadaten/blatt.pdf?key=abc");
  expect(publicLinkUrl("", "https://example.test")).toBe("");
});
