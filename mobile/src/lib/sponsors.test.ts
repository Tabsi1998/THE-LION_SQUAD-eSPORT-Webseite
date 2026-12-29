import { API_URL } from "../config";
import { groupSponsorsByTier, normalizeSponsorTier, sponsorHref } from "./sponsors";

// In der App standen alle Sponsoren gleich groß in gleichen Boxen (#244).

test("unbekannte oder fehlende Stufen zählen als Bronze", () => {
  expect(normalizeSponsorTier("gold")).toBe("gold");
  expect(normalizeSponsorTier("MAIN")).toBe("main");
  expect(normalizeSponsorTier("")).toBe("bronze");
  expect(normalizeSponsorTier("premium")).toBe("bronze");
});

test("Gruppen in Stufenreihenfolge, leere Stufen fehlen", () => {
  const groups = groupSponsorsByTier([
    { id: "1", tier: "bronze" },
    { id: "2", tier: "main" },
    { id: "3", tier: "gold" },
    { id: "4", tier: null },
  ]);
  expect(groups.map((group) => group.tier.key)).toEqual(["main", "gold", "bronze"]);
  expect(groups[2].items.map((item) => item.id)).toEqual(["1", "4"]);
  expect(groups[0].tier.perRow).toBe(1);
});

// Reichweite (#1955): ein Tipp auf die Kachel zählt als Klick aus der App - nur ein Tageszähler, keine Kennung.
test("Sponsor-Link geht über die zählende Weiterleitung mit Quelle app", () => {
  expect(sponsorHref({ id: "s 1", link: "https://probefirma.example" })).toBe(`${API_URL}/sponsors/s%201/besuch?quelle=app`);
});

test("ohne Website kein Link, ohne Kennung oder ohne http(s) der direkte", () => {
  expect(sponsorHref({ id: "s1", link: "" })).toBe("");
  expect(sponsorHref(null)).toBe("");
  expect(sponsorHref({ link: "https://probefirma.example" })).toBe("https://probefirma.example");
  expect(sponsorHref({ id: "s1", url: "probefirma.example" })).toBe("https://probefirma.example");
  // Die Weiterleitung liest nur „link“ - ein altes „url“ allein liefe dort ins Leere, also direkt öffnen.
  expect(sponsorHref({ id: "s1", url: "https://probefirma.example" })).toBe("https://probefirma.example");
});
