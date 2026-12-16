// Fast Lap und Event als Vorlage kopieren (#1658, aus #1385): Datumsvorschlag und was an den Server geht. Was die
// Kopie übernimmt, entscheidet der Server (`services/item_copies.py`).
import { fromViennaInput, viennaInputValue } from "@/lib/vienna";

const WEEK_DAYS = 7;

/**
 * Vorschlag für den Beginn der Kopie: derselbe Wochentag ein Jahr später (52 Wochen), dieselbe Wiener Uhrzeit - auch
 * über die Zeitumstellung. Als Feldwert („JJJJ-MM-TTTHH:MM“), leer ohne gültigen Beginn.
 */
export function nextYearStart(value) {
  const input = viennaInputValue(value);
  if (!input) return "";
  const [day, clock] = input.split("T");
  const [year, month, date] = day.split("-").map(Number);
  const moved = new Date(Date.UTC(year, month - 1, date + 52 * WEEK_DAYS));
  return `${moved.toISOString().slice(0, 10)}T${clock}`;
}

/** Was „Kopieren“ an den Server schickt - je Art. Leere Felder fallen weg. */
export function copyPayload(kind, form) {
  const title = String(form?.title || "").trim();
  const start = fromViennaInput(form?.start_date || "");
  if (kind === "event") {
    return { name: title, ...(start ? { start_date: start } : {}), with_program: !!form?.with_program };
  }
  return { title, ...(start ? { start_date: start } : {}), ...(form?.event_id ? { event_id: form.event_id } : {}) };
}

/** Wohin es nach dem Kopieren geht: in die Bearbeitung der Kopie. */
export function copyTarget(kind, id) {
  return kind === "event" ? `/admin/events/${id}` : `/admin/f1/${id}`;
}
