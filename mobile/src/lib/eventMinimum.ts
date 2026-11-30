import { formatWhen } from "./format";

// Mindestanzahl bis zu einer Frist (#2614) in der App - dieselben Wörter wie im Web (frontend/src/lib/eventMinimum.js).
// Den Stand rechnet der Server (`event.minimum`, services/event_minimum.py); ist die Anzeige ausgeschaltet, schickt er
// weder Einstellung noch Stand.

export type EventMinimum = {
  count: number;
  deadline: string;
  count_companions?: boolean;
  public?: boolean;
  have?: number;
  companions?: number;
  missing?: number;
  deadline_passed?: boolean;
  state?: "open" | "reached" | "short";
};

/** „Person“/„Personen“, wenn Begleitpersonen mitzählen, sonst „Anmeldung“/„Anmeldungen“. */
export function minimumUnit(countCompanions: boolean | undefined, count: number): string {
  if (countCompanions) return count === 1 ? "Person" : "Personen";
  return count === 1 ? "Anmeldung" : "Anmeldungen";
}

/**
 * Die Zeile im Fakten-Kasten: „Findet ab 8 Anmeldungen statt“, darunter „Noch 3 bis Fr 18. Dezember · 18:00“. Keine
 * Zeile ohne Mindestzahl, bei einem abgesagten oder vergangenen Event und wenn die Verwaltung die Anzeige ausschaltet.
 */
export function minimumFact(
  event: { minimum?: EventMinimum | null; status?: string } | null | undefined,
  { now = new Date(), over = false }: { now?: Date; over?: boolean } = {},
): { key: "minimum"; label: string; title: string; lines: string[] } | null {
  const minimum = event?.minimum;
  if (!minimum || minimum.public === false || over || event?.status === "cancelled") return null;
  const title = `Findet ab ${minimum.count} ${minimumUnit(minimum.count_companions, minimum.count)} statt`;
  let line: string;
  if (minimum.state === "reached") line = "Mindestzahl erreicht.";
  else if (minimum.state === "short") line = "Bis zur Frist nicht erreicht – der Verein entscheidet, ob das Event stattfindet.";
  else line = `Noch ${minimum.missing} bis ${formatWhen(minimum.deadline, { now })}`;
  return { key: "minimum", label: "Mindestzahl", title, lines: [line] };
}
