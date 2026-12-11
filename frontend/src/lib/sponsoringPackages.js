// Sponsoring-Pakete 2026 (#2930): die Leistungen je Stufe aus der Paketbeschreibung („Sponsoringpakete“, Stand 12/2026),
// Wort für Wort. Jede Stufe beinhaltet alle Leistungen der Stufen darunter - deshalb trägt eine Leistung ihre Stufe und
// alle höheren. Preise stehen hier nicht: sie kommen aus den Dolibarr-Leistungen SPO-… (Sponsoring-Bericht, #2723).
// Verwaltung → Sponsoren → „Sponsor werden“ setzt die Liste mit einem Knopf ein; gespeichert wird erst mit „Speichern“.
// Ändert sich die Paketbeschreibung, hier anpassen - nichts dazuerfinden.

export const PACKAGE_TIERS = ["platinum", "gold", "silver", "bronze"];

const FROM = {
  bronze: ["platinum", "gold", "silver", "bronze"],
  silver: ["platinum", "gold", "silver"],
  gold: ["platinum", "gold"],
  platinum: ["platinum"],
};

const ROWS = [
  ["bronze", "Website", "Logo inkl. Verlinkung auf der Sponsoring-Seite"],
  ["bronze", "Social Media & Streams", "1 Sponsorennennung auf unseren Social-Media-Kanälen"],
  ["bronze", "Social Media & Streams", "Verlinkung in Discord im Sponsoring Bereich"],
  ["bronze", "Grafiken & Medien", "Logo in Sponsor-Übersichtsgrafiken"],
  ["bronze", "Verein & Öffentlichkeitsarbeit", "Nennung als offizieller Unterstützer des Vereins (intern)"],

  ["silver", "Website", "Zusätzliche Platzierung im Sponsorenheader Bereich"],
  ["silver", "Social Media & Streams", "2–3 Sponsorennennungen (Feed oder Story möglich)"],
  ["silver", "Print, Merchandise & Werbemittel", "Logo-Druck auf Flyern"],
  ["silver", "Grafiken & Medien", "Logo auf Vereins- und Turniergrafiken"],
  ["silver", "Grafiken & Medien", "Erwähnung bei Intros / Outros (Grafik oder Text, falls vorhanden)"],

  ["gold", "Website", "Hervorgehobene Logo-Platzierung"],
  ["gold", "Website", "Verlinkung auf Sponsoring-Seite & Startseite"],
  ["gold", "Social Media & Streams", "Regelmäßige Sponsorennennungen (2x pro Quartal)"],
  ["gold", "Social Media & Streams", "Logo-Einbindung beim offiziellen Vereinsstream"],
  ["gold", "Social Media & Streams", "Darstellung im Stream-Overlay (z. B. Sponsorleiste, Start, Pause usw.)"],
  ["gold", "Print, Merchandise & Werbemittel", "Logo-Druck auf ausgewähltem Vereins-Merchandise"],
  ["gold", "Print, Merchandise & Werbemittel", "Logo auf Rollups (falls vorhanden)"],
  ["gold", "Print, Merchandise & Werbemittel", "Möglichkeit zur Aufstellung von Firmenmaterial"],
  ["gold", "Grafiken & Medien", "Prominente Platzierung auf Grafiken"],

  ["platinum", "Website", "Prominenteste Logo-Platzierung"],
  ["platinum", "Social Media & Streams", "Aktive Einbindung in Beiträge, Aktionen oder Highlights"],
  ["platinum", "Social Media & Streams", "Regelmäßige Hervorhebung als Hauptpartner (min. 1x im Monat)"],
  ["platinum", "Social Media & Streams", "Logo-Einbindung bei allen teilnehmenden Mitglieder-Streams des Vereins"],
  ["platinum", "Print, Merchandise & Werbemittel", "Größte Logo-Darstellung auf Flyern & Merchandise"],
  ["platinum", "Print, Merchandise & Werbemittel", "Prominente Platzierung auf Rollups"],
  ["platinum", "Print, Merchandise & Werbemittel", "Aufdruck auf Banner möglich"],
  ["platinum", "Zusammenarbeit", "Individuelle Abstimmung der Leistungen möglich"],
];

/** Die Leistungen der Pakete als Formular-Zeilen (Bereich, Leistung, Stufen) - jedes Mal eine frische Kopie. */
export function packageBenefits() {
  return ROWS.map(([from, group, label]) => ({ label, group, tiers: [...FROM[from]] }));
}
