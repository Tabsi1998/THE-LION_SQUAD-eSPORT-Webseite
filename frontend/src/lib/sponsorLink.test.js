import { API } from "./api";
import { sponsorHref, sponsorQrLink } from "./sponsorLink";

describe("sponsorHref (#1955)", () => {
  test("mit Kennung und Website geht der Link über die zählende Weiterleitung, mit Stelle", () => {
    expect(sponsorHref({ id: "s 1", link: "https://probefirma.example" }, "home"))
      .toBe(`${API}/sponsors/s%201/besuch?quelle=home`);
  });

  test("eine unbekannte Stelle heißt „other“", () => {
    expect(sponsorHref({ id: "s1", link: "https://probefirma.example" }, "irgendwo")).toBe(`${API}/sponsors/s1/besuch?quelle=other`);
  });

  test("ohne Website gibt es keinen Link, ohne Kennung den direkten", () => {
    expect(sponsorHref({ id: "s1", link: "" }, "home")).toBeUndefined();
    expect(sponsorHref(null, "home")).toBeUndefined();
    expect(sponsorHref({ link: "https://probefirma.example" }, "home")).toBe("https://probefirma.example");
  });
});

describe("sponsorQrLink (#1955)", () => {
  test("ein Scan zählt unter „qr“, die Adresse ist immer vollständig", () => {
    const link = sponsorQrLink({ id: "s1", link: "https://probefirma.example" }, "https://verein.example/");
    expect(link.endsWith("/sponsors/s1/besuch?quelle=qr")).toBe(true);
    expect(link).toMatch(/^https?:\/\//);
  });

  test("ohne Kennung oder Website kein QR-Link", () => {
    expect(sponsorQrLink({ link: "https://probefirma.example" }, "https://verein.example")).toBeUndefined();
    expect(sponsorQrLink({ id: "s1", link: "" }, "https://verein.example")).toBeUndefined();
  });

  test("archivierte Sponsoren bekommen keinen QR-Link - die Weiterleitung kennt sie nicht mehr", () => {
    expect(sponsorQrLink({ id: "s1", link: "https://probefirma.example", is_active: false }, "https://verein.example")).toBeUndefined();
  });
});
