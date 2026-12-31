import fs from "fs";
import path from "path";
import { targetFromUrl } from "./rootNavigation";

// Mail-, Push- und FAQ-Links des Backends auf /mein-bereich (#2580): Jeder Link, den der Server setzt, hat in der App eine
// feste Stelle, nicht die Übersicht als Notlösung. Der Wächter liest die Links aus backend/services und backend/routes.
// Ein neuer Link schlägt hier an, bis er in der Tabelle steht und damit geprüft ist.

const detail = (screen: string, params?: Record<string, unknown>) => ({ kind: "detail", screen, params });
const tab = (tabName: string, screen: string, params?: Record<string, unknown>) => ({ kind: "tab", tab: tabName, screen, params });

// Platzhalter in f-Strings ({meeting_id}, {int(invoice_id)} …) stehen hier als „5“.
const ERWARTET: Record<string, unknown> = {
  "/mein-bereich": tab("ProfileTab", "MeinBereich"),
  "/mein-bereich/profil": detail("MeinBereichGruppe", { gruppe: "profil" }),
  "/mein-bereich/profil?tab=gaming": detail("ProfileEdit"),
  "/mein-bereich/profil?tab=socials": detail("ProfileEdit"),
  "/mein-bereich/profil?tab=socials&link=discord": detail("ProfileEdit"),
  "/mein-bereich/mitgliedschaft": detail("MeinBereichGruppe", { gruppe: "mitgliedschaft" }),
  "/mein-bereich/rechnungen": detail("MyInvoices", undefined),
  "/mein-bereich/rechnungen?invoice=d-5": detail("MyInvoices", { invoice: "d-5" }),
  "/mein-bereich/rechnungen?tab=gewinne": detail("MyPrizes"),
  "/mein-bereich/rechnungen?tab=strafen": detail("MeinBereichGruppe", { gruppe: "rechnungen", ziel: "strafen" }),
  "/mein-bereich/verein": tab("VereinTab", "VereinHub"),
  "/mein-bereich/verein/versammlungen": detail("MemberMeetings"),
  "/mein-bereich/verein/versammlungen?meeting=5": detail("MemberMeetings"),
  "/mein-bereich/verein/helfen": detail("MemberHelperShifts"),
  "/mein-bereich/verein/helfen?event=5": detail("MemberHelperShifts", { event: 5 }),
  "/mein-bereich/verein/dokumente": detail("MemberDocuments"),
  "/mein-bereich/verein/news": detail("NewsList", { scope: "club" }),
  "/mein-bereich/verein/vorteile": detail("InfoCenter", { section: "benefits" }),
  "/mein-bereich/benachrichtigungen": detail("MeinBereichGruppe", { gruppe: "benachrichtigungen" }),
  "/mein-bereich/benachrichtigungen?bereich=mail": detail("MeinBereichGruppe", { gruppe: "benachrichtigungen", ziel: "sammel-mail" }),
  "/mein-bereich/konto": detail("MeinBereichGruppe", { gruppe: "konto" }),
  "/mein-bereich/datenschutz?tab=loeschung": detail("MeinBereichGruppe", { gruppe: "datenschutz", ziel: "loeschung" }),
};

function pythonDateien(dir: string): string[] {
  if (!fs.existsSync(dir)) return [];
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) return pythonDateien(full);
    return entry.name.endsWith(".py") ? [full] : [];
  });
}

function backendLinks(): string[] {
  const backend = path.resolve(__dirname, "../../../backend");
  const links = new Set<string>();
  for (const file of [...pythonDateien(path.join(backend, "services")), ...pythonDateien(path.join(backend, "routes"))]) {
    const source = fs.readFileSync(file, "utf8");
    // Ein Link beginnt direkt nach einem Anführungszeichen oder nach {base}/{origin}; Platzhalter dürfen Anführungszeichen enthalten.
    for (const match of source.matchAll(/["'](?:\{[a-z_]+\})?(\/mein-bereich(?:[^"'\s{}]|\{[^}]*\})*)/g)) {
      links.add(match[1].replace(/\{[^}]*\}/g, "5"));
    }
  }
  return [...links].sort();
}

test("jeder /mein-bereich-Link des Backends hat in der App seine Stelle", () => {
  const links = backendLinks();
  if (!links.length) return; // nur die App ausgecheckt - dann gibt es nichts zu vergleichen
  expect(links).toEqual(Object.keys(ERWARTET).sort());
  for (const link of links) expect([link, targetFromUrl(link)]).toEqual([link, ERWARTET[link]]);
});

test("auch mit Adresse der Website davor führen die Links an dieselbe Stelle", () => {
  for (const [link, target] of Object.entries(ERWARTET)) expect([link, targetFromUrl(`https://lionsquad.at${link}`)]).toEqual([link, target]);
});
