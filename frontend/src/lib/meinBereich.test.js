import { GRUPPEN, gruppeZuPfad, gruppenFuer } from "./meinBereich";
import { GRUPPEN_TEXT, reiterPfad, zweiFaktorPfad } from "./meinBereichSeiten";
import { legacyTarget } from "./meinBereichAlt";

// „Mein Bereich“ (#2059): acht Gruppen wie im Issue, alte Adressen leiten mit Suche und Anker weiter, „Zu tun“ aus
// vorhandenen Daten.

test("die acht Gruppen stehen in der Reihenfolge des Issues, Verein nur für Mitglieder", () => {
  expect(GRUPPEN.map((item) => item.label)).toEqual([
    "Einstellungen", "Profil", "Mitgliedschaft", "Rechnungen & Unterlagen", "Verein", "Benachrichtigungen", "Konto & Sicherheit", "Datenschutz",
  ]);
  expect(gruppenFuer({ mitglied: false }).map((item) => item.key)).not.toContain("verein");
  expect(gruppenFuer({ mitglied: true }).map((item) => item.key)).toContain("verein");
  for (const item of GRUPPEN) expect(item.path.startsWith("/einstellungen")).toBe(true);
  // Jede Gruppe außer der Übersicht hat ihre Zeile Text für Liste und Dashboard.
  for (const item of GRUPPEN) expect(GRUPPEN_TEXT[item.key], item.key).toBeTruthy();
});

test("die Gruppe zu einer Adresse - auch für Unterseiten, nie außerhalb", () => {
  expect(gruppeZuPfad("/einstellungen")).toBe("start");
  expect(gruppeZuPfad("/einstellungen/")).toBe("start");
  expect(gruppeZuPfad("/einstellungen/verein/versammlungen")).toBe("verein");
  expect(gruppeZuPfad("/einstellungen/konto")).toBe("konto");
  expect(gruppeZuPfad("/einstellungen/gibtsnicht")).toBeNull();
  expect(gruppeZuPfad("/einstellungen/start")).toBeNull();
  expect(gruppeZuPfad("/profile")).toBeNull();
});

test("Reiter-Adressen: der erste Reiter ist die Gruppe selbst", () => {
  expect(reiterPfad("rechnungen")).toBe("/einstellungen/rechnungen");
  expect(reiterPfad("rechnungen", "gewinne")).toBe("/einstellungen/rechnungen?tab=gewinne");
  expect(reiterPfad("profil", "socials", "link=discord")).toBe("/einstellungen/profil?link=discord&tab=socials");
});

const CASES = [
  // /profile und seine Reiter
  ["/profile", "", "", "/einstellungen/profil"],
  ["/profile", "?tab=basic", "", "/einstellungen/profil"],
  ["/profile", "?tab=gaming", "", "/einstellungen/profil?tab=gaming"],
  ["/profile", "?tab=socials&link=discord", "", "/einstellungen/profil?tab=socials&link=discord"],
  ["/profile", "?tab=socials&linked=steam", "", "/einstellungen/profil?tab=socials&linked=steam"],
  ["/profile", "?tab=edit", "", "/einstellungen/profil"],
  ["/profile", "?tab=notifications", "#dieser-browser", "/einstellungen/benachrichtigungen#dieser-browser"],
  ["/profile", "?tab=notifications&bereich=mail", "", "/einstellungen/benachrichtigungen?bereich=mail"],
  ["/profile", "?tab=security&mfa=required&next=%2Fadmin", "", "/einstellungen/konto?mfa=required&next=%2Fadmin"],
  ["/profile", "?tab=sessions", "", "/einstellungen/konto"],
  ["/profile", "?tab=appearance", "", "/einstellungen/konto?tab=appearance"],
  ["/profile", "?tab=calendar", "", "/einstellungen/konto?tab=calendar"],
  ["/profile", "?tab=about", "", "/einstellungen/konto?tab=about"],
  ["/profile", "?tab=privacy", "", "/einstellungen/datenschutz"],
  ["/profile", "?tab=invoices&invoice=d-501", "", "/einstellungen/rechnungen?invoice=d-501"],
  ["/profile", "?tab=invoices&invoice=../x", "", "/einstellungen/rechnungen"],
  ["/profile", "?tab=prizes", "", "/einstellungen/rechnungen?tab=gewinne"],
  ["/profile", "?tab=unbekannt", "", "/einstellungen/profil"],
  // was keine Einstellung ist, bleibt, wo es ist
  ["/profile", "?tab=teams", "", "/teams"],
  ["/profile", "?tab=friends", "", "/players"],
  ["/profile", "?tab=achievements", "", "/u/me?tab=achievements"],
  ["/profile", "?tab=honours", "", "/u/me?tab=honours"],
  ["/profile", "?tab=inbox&to=u-9", "", "/messages/u-9"],
  ["/profile", "?tab=inbox", "", "/messages"],
  // Mitgliederbereich
  ["/members/area", "", "#versammlung", "/einstellungen/verein#versammlung"],
  ["/mitgliederbereich", "", "", "/einstellungen/verein"],
  ["/member-area", "", "", "/einstellungen/verein"],
  ["/members/membership", "", "#mitgliedskarte", "/einstellungen/mitgliedschaft#mitgliedskarte"],
  ["/members/meetings", "?meeting=12", "", "/einstellungen/verein/versammlungen?meeting=12"],
  ["/members/helfen", "?event=5", "", "/einstellungen/verein/helfen?event=5"],
  ["/members/documents", "", "", "/einstellungen/verein/dokumente"],
  ["/members/news", "", "", "/einstellungen/verein/news"],
  ["/members/benefits", "", "", "/einstellungen/verein/vorteile"],
  // Konto
  ["/account/invoices", "?invoice=d-7", "", "/einstellungen/rechnungen?invoice=d-7"],
  ["/account/invoices", "", "", "/einstellungen/rechnungen"],
  ["/account/documents", "", "", "/einstellungen/rechnungen?tab=unterlagen"],
  ["/my/prizes", "", "", "/einstellungen/rechnungen?tab=gewinne"],
  ["/me/prizes", "", "", "/einstellungen/rechnungen?tab=gewinne"],
  ["/my/penalties", "", "", "/einstellungen/rechnungen?tab=strafen"],
  ["/privacy-account", "", "", "/einstellungen/datenschutz?tab=daten"],
  // „Mein Bereich“ → „Einstellungen“ (#2753): Gruppe, Suche und Anker bleiben.
  ["/mein-bereich", "", "", "/einstellungen"],
  ["/mein-bereich/", "", "", "/einstellungen"],
  ["/mein-bereich/rechnungen", "?tab=gewinne", "", "/einstellungen/rechnungen?tab=gewinne"],
  ["/mein-bereich/verein/versammlungen", "?meeting=7", "#abstimmung", "/einstellungen/verein/versammlungen?meeting=7#abstimmung"],
  ["/mein-bereich/benachrichtigungen", "", "#dieser-browser", "/einstellungen/benachrichtigungen#dieser-browser"],
];

test.each(CASES)("%s%s%s → %s", (pathname, search, hash, expected) => {
  expect(legacyTarget({ pathname, search, hash })).toBe(expected);
});

test("öffentliche Adressen gehören nicht dazu: /u/me, /members/<slug>, /consent", () => {
  expect(legacyTarget({ pathname: "/mein-bereichX" })).toBeNull();
  expect(legacyTarget({ pathname: "/u/me" })).toBeNull();
  expect(legacyTarget({ pathname: "/members/luna-byte" })).toBeNull();
  expect(legacyTarget({ pathname: "/members" })).toBeNull();
  expect(legacyTarget({ pathname: "/consent" })).toBeNull();
});

test("Zwei-Faktor-Weg führt zu Konto & Sicherheit, mit dem Ziel danach", () => {
  expect(zweiFaktorPfad("/admin")).toBe("/einstellungen/konto?mfa=required&next=%2Fadmin");
  expect(zweiFaktorPfad()).toBe("/einstellungen/konto?mfa=required");
});

test("im Menü sind Dashboard und Einstellungen auf einen Blick verschieden: Einstellungen tragen das Zahnrad (#2753)", async () => {
  const { Settings, LayoutDashboard } = await import("lucide-react");
  const start = GRUPPEN.find((item) => item.key === "start");
  expect(start.icon).toBe(Settings);
  expect(start.icon).not.toBe(LayoutDashboard);
});
